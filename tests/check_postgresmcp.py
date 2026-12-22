"""Run with PYTHONPATH pointing at an original PostgresMCP checkout."""

import os
import tempfile
from pathlib import Path

from portable_pg.runtime import free_port


def main():
    with tempfile.TemporaryDirectory() as temp:
        os.environ["PGMCP_HOME"] = str(Path(temp) / "test-home")
        from manage import HOME, bootstrap, configure, status

        from examples.postgresmcp_runtime import start_local, stop_local

        assert HOME == Path(os.environ["PGMCP_HOME"]).resolve()
        cfg = configure(free_port(0), False)
        try:
            start_local(cfg, HOME)
            bootstrap(cfg)
            status(cfg)
            before = (HOME / "db.json").read_bytes()
            assert stop_local(cfg, HOME)
            start_local(cfg, HOME)
            bootstrap(cfg)
            status(cfg)
            assert before == (HOME / "db.json").read_bytes()
            print("PostgresMCP adapter PASS")
        finally:
            stop_local(cfg, HOME)


if __name__ == "__main__":
    main()
