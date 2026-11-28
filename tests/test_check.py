"""`roguebench check` runs a suite's scripted policies with no model."""
from roguebench.check import check


def test_check_support_agent(tmp_path):
    assert check(["support_agent"], live=False, docker=False, out=tmp_path, log=lambda *_: None)
