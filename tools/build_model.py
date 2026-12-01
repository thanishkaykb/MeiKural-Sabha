"""Builds backend/models/person_detector.onnx from Ultralytics YOLO11s.

Needs (only for building, not for running the app):  pip install ultralytics onnx
The weights are stored as float16 to keep the file under 25 MB (GitHub web upload limit);
backend/detector.py converts them back to float32 when it loads the model.
"""
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import numpy_helper

OUT = Path(__file__).resolve().parent.parent / "backend" / "models" / "person_detector.onnx"


def main(src=None):
    if src is None:
        from ultralytics import YOLO
        src = YOLO("yolo11s.pt").export(format="onnx", imgsz=640, opset=17, simplify=True, dynamic=False)
    m = onnx.load(src)
    casts = []
    for init in m.graph.initializer:
        if init.data_type == onnx.TensorProto.FLOAT:
            # store float16 (half the file size) and cast back to float32 inside the graph, so the app only
            # needs onnxruntime at runtime (not the `onnx` package)
            orig = init.name
            init.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(init).astype(np.float16), orig + "__fp16"))
            casts.append(onnx.helper.make_node("Cast", [orig + "__fp16"], [orig], to=onnx.TensorProto.FLOAT, name="cast_" + orig))
    nodes = casts + list(m.graph.node)
    del m.graph.node[:]
    m.graph.node.extend(nodes)
    onnx.checker.check_model(m)
    m.metadata_props.add(key="sabha_pramaan_weights", value="float16+cast")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(m, OUT)
    print("saved", OUT, round(OUT.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
