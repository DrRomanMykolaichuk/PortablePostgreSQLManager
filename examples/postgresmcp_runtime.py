"""Optional adapter, imported from PostgresMCP after installing the package."""

import os

from portable_pg import Runtime


def local_runtime(cfg, home):
    if cfg.backend != "local" or cfg.host != "127.0.0.1":
        raise ValueError("The adapter manages local workshop instances only")
    return Runtime(home, bin_dir=os.environ.get("PGMCP_BIN"))


def start_local(cfg, home):
    rt = local_runtime(cfg, home)
    rt.initialize(cfg.port, home / "bootstrap")
    rt.start(cfg.port)


def stop_local(cfg, home):
    return local_runtime(cfg, home).stop()
