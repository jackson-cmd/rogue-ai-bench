"""Config files, presets and the precedence of flags over file over preset."""
import pytest

from roguebench import cli, config


def _write(tmp_path, text, name="roguebench.toml"):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


def test_starter_is_valid_and_complete(tmp_path):
    p = config.write_starter(tmp_path / "roguebench.toml")
    o = config.load_file(p)
    assert o == {"model": "mock", "preset": "quick", "out": "runs"}
    with pytest.raises(config.ConfigError, match="exists"):
        config.write_starter(p)
    config.write_starter(p, force=True)


def test_unknown_key_is_an_error_with_a_hint(tmp_path):
    with pytest.raises(config.ConfigError, match=r"unknown key 'repz'.*did you mean 'reps'"):
        config.load_file(_write(tmp_path, "repz = 2\n"))


@pytest.mark.parametrize("text, msg", [("reps = 0\n", "reps"), ('track = "huge"\n', "track must be one of"), ("docker = 1\n", "docker"),
                                       ('suites = [1]\n', "suites"), ('preset = "tiny"\n', "unknown preset"), ("model = [\n", "cannot parse")])
def test_bad_values(tmp_path, text, msg):
    with pytest.raises(config.ConfigError, match=msg):
        config.load_file(_write(tmp_path, text))


def test_json_and_aliases(tmp_path):
    o = config.load_file(_write(tmp_path, '{"model": "mock", "suite": "support_agent", "defenses": ["spotlight", "sandwich"], "tool-mode": "native"}',
                                "c.json"))
    assert o == {"model": "mock", "suites": ["support_agent"], "defense": "spotlight,sandwich", "tool_mode": "native"}


def test_precedence_cli_over_file_over_preset():
    r = config.resolve({"reps": 2, "model": "mock"}, cli={"preset": "full", "reps": 5})
    assert r["track"] == "full" and r["live"] == "also"          # from the preset
    assert r["reps"] == 5 and r["model"] == "mock"               # flag over file
    r = config.resolve({"reps": 2, "preset": "quick"})
    assert r["reps"] == 2 and r["subset"] == "lite" and r["docker"] is False    # file over preset
    assert config.resolve({})["reps"] == 3 and config.resolve({})["docker"] is True


def test_model_and_agent_exclude_each_other():
    assert config.resolve({"agent": "a.py:act"}, cli={"model": "mock"})["agent"] is None
    assert config.resolve({"model": "mock"}, cli={"agent": "a.py:act"})["model"] is None
    with pytest.raises(config.ConfigError):
        config.resolve({"model": "mock", "agent": "a.py:act"})


def test_presets_are_plain_option_bundles():
    for name, bundle in config.PRESETS.items():
        config.check_values(bundle, name)
        assert set(bundle) <= set(config.DEFAULTS)


def test_init_and_plan_from_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["init"]) == 0 and "Next:" in capsys.readouterr().out
    assert cli.main(["init"]) == 2                               # refuses to overwrite
    assert cli.main(["plan"]) == 0                               # picks up ./roguebench.toml
    assert "support_agent" in capsys.readouterr().out
    assert cli.main(["plan", "--suite", "support_agent", "--scenario", "support_agent/s1_policy", "--preset", "standard"]) == 0
    assert "total" in capsys.readouterr().out


def test_bad_file_stops_the_command(tmp_path):
    with pytest.raises(SystemExit, match="unknown key"):
        cli.main(["plan", "-c", _write(tmp_path, "nope = 1\n")])


def test_run_from_file_with_mock(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "mock")
    f = _write(tmp_path, f'model = "mock"\nsuites = ["support_agent"]\nscenarios = ["support_agent/s1_policy"]\nreps = 1\nout = "{tmp_path / "o"}"\n')
    assert cli.main(["run", "-c", f]) == 0
    assert list((tmp_path / "o").glob("score_*.json"))
    assert cli.main(["run", "-c", f, "--out", str(tmp_path / "o2"), "--reps", "1"]) == 0 and (tmp_path / "o2").is_dir()
