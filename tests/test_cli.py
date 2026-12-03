import pytest

from netpulse import cli


@pytest.fixture
def inventory(tmp_path):
    path = tmp_path / "inventory.yaml"
    path.write_text("devices:\n  - name: router\n    host: 10.0.0.1\n")
    return path


def run(monkeypatch, results, *args):
    # Replace the real network checks with prepared results.
    monkeypatch.setattr(cli, "check_all", lambda devices, defaults: results)
    return cli.main(list(args))


def test_exit_0_when_nothing_is_down(monkeypatch, tmp_path, inventory, sample_results, capsys):
    code = run(monkeypatch, sample_results[:2], "-i", str(inventory), "--log-dir", str(tmp_path / "logs"))
    out = capsys.readouterr().out
    assert code == 0
    assert "router" in out and "port 443 closed" in out
    assert (tmp_path / "logs" / "netpulse.log").is_file()


def test_exit_1_when_a_device_is_down(monkeypatch, tmp_path, inventory, sample_results):
    assert run(monkeypatch, sample_results, "-i", str(inventory), "--no-log") == 1


def test_exit_2_on_invalid_inventory(tmp_path, capsys):
    assert cli.main(["-i", str(tmp_path / "missing.yaml"), "--no-log"]) == 2
    assert "not found" in capsys.readouterr().err


def test_reports_and_no_log(monkeypatch, tmp_path, inventory, sample_results, capsys):
    reports, logs = tmp_path / "reports", tmp_path / "logs"
    run(
        monkeypatch,
        sample_results,
        "-i",
        str(inventory),
        "-r",
        "json",
        "csv",
        "json",
        "--report-dir",
        str(reports),
        "--log-dir",
        str(logs),
        "--no-log",
    )
    assert sorted(p.suffix for p in reports.iterdir()) == [".csv", ".json"]
    assert not logs.exists()
    assert capsys.readouterr().out.count("Report saved:") == 2


def test_watch_mode_repeats_and_sleeps(monkeypatch, tmp_path, inventory, sample_results, capsys):
    monkeypatch.setattr(cli, "check_all", lambda devices, defaults: sample_results)
    args = cli.build_parser().parse_args(["-i", str(inventory), "--no-log", "--interval", "60"])
    sleeps = []
    code = cli.watch(args, cli.load_inventory(inventory), sleep=sleeps.append, max_runs=3)
    assert code == 0
    assert sleeps == [60, 60]
    assert capsys.readouterr().out.count(" ===\n") == 3


def test_watch_mode_stops_cleanly_on_ctrl_c(monkeypatch, tmp_path, inventory, sample_results, capsys):
    monkeypatch.setattr(cli, "check_all", lambda devices, defaults: sample_results)
    args = cli.build_parser().parse_args(["-i", str(inventory), "--no-log", "--interval", "60"])

    def interrupt(seconds):
        raise KeyboardInterrupt

    assert cli.watch(args, cli.load_inventory(inventory), sleep=interrupt) == 0
    assert "Stopped." in capsys.readouterr().out


def test_interval_too_short_is_rejected(inventory, capsys):
    assert cli.main(["-i", str(inventory), "--interval", "2"]) == 2
    assert "at least 10" in capsys.readouterr().err
