from src.quality.checks import has_error_failures


def test_error_quality_failure_blocks_mart():
    assert has_error_failures([{"severity":"ERROR","passed":False}])
    assert not has_error_failures([{"severity":"WARN","passed":False}])
    assert not has_error_failures([{"severity":"ERROR","passed":True}])
