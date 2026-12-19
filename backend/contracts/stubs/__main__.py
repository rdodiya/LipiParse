"""python -m contracts.stubs --kind ocr --port 8101 [--broken no_manifest]"""
import argparse

import uvicorn

from . import BROKEN, create_stub
from .. import KINDS

parser = argparse.ArgumentParser(description="Run a contract stub server")
parser.add_argument("--kind", required=True, choices=KINDS)
parser.add_argument("--port", type=int, default=8100)
parser.add_argument("--broken", choices=BROKEN, help="serve a deliberately broken variant (the suite must fail against it)")
args = parser.parse_args()
uvicorn.run(create_stub(args.kind, broken=args.broken), host="127.0.0.1", port=args.port)
