# =============================================================================
# export_model.py: makes the files the app uses from a trained model
# =============================================================================
#   python export_model.py <folder with model.pt>
#
# Writes find.onnx and points.onnx, which run without PyTorch or a graphics
# card, and model.json (name, species, sizes). Numbers are stored at half
# precision, so the files are half the size; the app computes at full precision.
# =============================================================================

import json
import os
import sys

import numpy as np
import onnx
import torch
from onnx import TensorProto, helper, numpy_helper

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import train_body_condition as t  # noqa: E402


class Places(torch.nn.Module):
    """A network, and reading the points off its maps (as places() does)."""
    def __init__(self, net, size):
        super().__init__()
        self.net = net
        w, h = size[0] // 2, size[1] // 2
        self.h, self.w = h, w
        self.register_buffer("x", torch.arange(w).float())
        self.register_buffer("y", torch.arange(h).float())

    def forward(self, image):
        maps = self.net(image)
        k = maps.shape[1]
        share = maps.reshape(-1, k, self.h * self.w).softmax(-1).reshape(-1, k, self.h, self.w)
        near = torch.nn.functional.avg_pool2d(share, 5, 1, 2)
        top = near.reshape(-1, k, self.h * self.w).argmax(-1)
        y, x = torch.div(top, self.w, rounding_mode="floor").float()[..., None], (top % self.w).float()[..., None]
        part = share * ((self.y - y).abs() <= 5).float()[..., None] * ((self.x - x).abs() <= 5).float()[..., None, :]
        sure = part.sum((2, 3))
        px = (part.sum(2) * self.x).sum(-1) / sure.clamp(min=1e-9)
        py = (part.sum(3) * self.y).sum(-1) / sure.clamp(min=1e-9)
        return torch.stack([px * 2 + 0.5, py * 2 + 0.5, sure], -1)


def halve(path):
    """Stores the large numbers at half precision."""
    model = onnx.load(path)
    casts = []
    for k, a in enumerate(model.graph.initializer):
        if a.data_type == TensorProto.FLOAT and np.prod(a.dims) > 1000:
            values, name = numpy_helper.to_array(a), a.name
            model.graph.initializer[k].CopyFrom(numpy_helper.from_array(values.astype(np.float16), name + "_half"))
            casts.append(helper.make_node("Cast", [name + "_half"], [name], to=TensorProto.FLOAT))
    for c in reversed(casts):
        model.graph.node.insert(0, c)
    onnx.checker.check_model(model)
    onnx.save(model, path)


def export(folder):
    saved = torch.load(os.path.join(folder, "model.pt"), map_location="cpu", weights_only=False)
    for part, out, click, size, n in (("find", 2, True, t.FIND, 1), ("points", 59, False, t.POINTS, 2)):
        net = t.Net(out, click=click, start=False)
        net.load_state_dict(saved[part])
        net = Places(net.float(), size).eval()
        path = os.path.join(folder, part + ".onnx")
        torch.onnx.export(net, (torch.zeros(n, 4 if click else 3, size[1], size[0]),), path, dynamo=False, opset_version=17,
                          input_names=["image"], output_names=["points"])
        halve(path)
    with open(os.path.join(folder, "model.json"), "w", encoding="utf-8") as f:
        json.dump({"name": os.path.basename(os.path.normpath(folder)), "species": saved["species"], "made": saved.get("made", ""),
                   "find": t.FIND, "points": t.POINTS, "ends": [t.NOSE, t.NOTCH], "whales": len(saved["trained_on"])}, f, indent=2)


if __name__ == "__main__":
    export(sys.argv[1])
