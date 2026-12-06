"""游戏客户端动态发现（game_locator）离线单元测试。"""

from pathlib import Path
from unittest.mock import patch

from src.core.game_locator import (
    DEFAULT_GOOGLE_PLAY_PACKAGE,
    DEFAULT_GOOGLE_PLAY_URI,
    ENV_GAME_EXE,
    GAME_EXE_NAME,
    _find_from_launcher_ini,
    calculate_pc_exe_path,
    find_launcher_exe,
    get_google_play_launch_uri,
    is_google_play_channel,
    normalize_launch_mode,
    read_game_channel_info,
    resolve_game_exe_from_path,
    resolve_launch_target,
)


def _create_fake_install(root: Path) -> tuple[Path, Path]:
    launcher_dir = root / "Petit Planet Launcher"
    game_dir = launcher_dir / "games" / "Petit Planet Game"
    game_dir.mkdir(parents=True)
    launcher_exe = launcher_dir / "launcher.exe"
    game_exe = game_dir / GAME_EXE_NAME
    launcher_exe.write_bytes(b"")
    game_exe.write_bytes(b"")
    return launcher_exe, game_exe


def test_resolve_game_exe_from_direct_file_and_launcher_dir(tmp_path: Path):
    launcher_exe, game_exe = _create_fake_install(tmp_path)

    assert resolve_game_exe_from_path(game_exe) == str(game_exe.resolve())
    assert resolve_game_exe_from_path(f'"{launcher_exe}" --arg=1') == str(game_exe.resolve())
    assert resolve_game_exe_from_path(launcher_exe.parent) == str(game_exe.resolve())
    assert resolve_game_exe_from_path(tmp_path / "missing.exe") is None


def test_env_var_takes_precedence_over_running_path(tmp_path: Path, monkeypatch):
    _, env_game = _create_fake_install(tmp_path / "env_install")
    _, running_game = _create_fake_install(tmp_path / "running_install")

    monkeypatch.setenv(ENV_GAME_EXE, str(env_game))
    assert calculate_pc_exe_path(str(running_game)) == str(env_game.resolve())


def test_calculate_pc_exe_path_falls_back_to_running_path_and_ini(tmp_path: Path, monkeypatch):
    monkeypatch.delenv(ENV_GAME_EXE, raising=False)
    _, game_exe = _create_fake_install(tmp_path)

    assert calculate_pc_exe_path(str(game_exe)) == str(game_exe.resolve())

    local_app = tmp_path / "LocalAppData"
    ini_dir = local_app / "PetitPlanet Launcher"
    ini_dir.mkdir(parents=True)
    (ini_dir / "config.ini").write_text(
        f"[Download]\ngameDir={game_exe.parent}\n",
        encoding="utf-8",
    )
    assert _find_from_launcher_ini(local_app) == str(game_exe.resolve())

    with (
        patch("src.core.game_locator._find_from_user_assist", return_value=None),
        patch("src.core.game_locator._find_from_registry", return_value=None),
        patch("src.core.game_locator._find_from_launcher_ini", return_value=str(game_exe.resolve())),
    ):
        assert calculate_pc_exe_path(None) == str(game_exe.resolve())


def test_find_launcher_exe_walks_up_from_game_dir(tmp_path: Path):
    launcher_exe, game_exe = _create_fake_install(tmp_path)
    assert find_launcher_exe(game_exe) == str(launcher_exe.resolve())


def test_read_channel_info_and_google_play_detection(tmp_path: Path):
    _, game_exe = _create_fake_install(tmp_path / "gp")
    game_dir = game_exe.parent
    (game_dir / "config.ini").write_text(
        "[General]\nchannel=1\nsub_channel=6\ncps=planetpcgoogle\n",
        encoding="utf-8",
    )
    (game_dir / "manifest.xml").write_text(
        f"<Manifest><PackageName>{DEFAULT_GOOGLE_PLAY_PACKAGE}</PackageName></Manifest>",
        encoding="utf-8",
    )

    info = read_game_channel_info(game_exe)
    assert info["channel"] == "1"
    assert info["sub_channel"] == "6"
    assert info["cps"] == "planetpcgoogle"
    assert info["package_name"] == DEFAULT_GOOGLE_PLAY_PACKAGE
    assert is_google_play_channel(game_exe) is True
    assert get_google_play_launch_uri(game_exe, require_registered=False) == DEFAULT_GOOGLE_PLAY_URI

    # 独立官方渠道不应被误判为 Google Play 渠道
    _, official_exe = _create_fake_install(tmp_path / "official")
    (official_exe.parent / "config.ini").write_text(
        "[General]\nchannel=1\nsub_channel=0\ncps=hoyoverse_pc\n",
        encoding="utf-8",
    )
    assert is_google_play_channel(official_exe) is False


def test_normalize_and_resolve_launch_target(tmp_path: Path):
    assert normalize_launch_mode("自动识别") == "auto"
    assert normalize_launch_mode("Google Play 启动器") == "google_play"
    assert normalize_launch_mode("官方启动器") == "launcher"
    assert normalize_launch_mode("直接启动客户端") == "direct"
    assert normalize_launch_mode("unknown") == "auto"

    launcher_exe, gp_game = _create_fake_install(tmp_path / "gp_auto")
    (gp_game.parent / "config.ini").write_text(
        "[General]\nchannel=1\nsub_channel=6\ncps=planetpcgoogle\n",
        encoding="utf-8",
    )
    with patch("src.core.game_locator.is_protocol_registered", return_value=True):
        assert resolve_launch_target("自动识别", game_exe=gp_game) == ("google_play", DEFAULT_GOOGLE_PLAY_URI)
        custom = "googleplaygames://launch/?pid=2&id=com.example.Custom"
        assert resolve_launch_target("自动识别", game_exe=gp_game, custom_uri=custom) == ("google_play", custom)

    # 协议未注册时回退到官方启动器
    with patch("src.core.game_locator.is_protocol_registered", return_value=False):
        assert resolve_launch_target("自动识别", game_exe=gp_game) == ("launcher", str(launcher_exe.resolve()))

    # 显式指定模式时尊重用户选择
    assert resolve_launch_target("直接启动客户端", game_exe=gp_game) == ("direct", str(gp_game.resolve()))
    assert resolve_launch_target("官方启动器", game_exe=gp_game) == ("launcher", str(launcher_exe.resolve()))
    assert resolve_launch_target("Google Play 启动器", game_exe=gp_game) == ("google_play", DEFAULT_GOOGLE_PLAY_URI)

    # 无启动器的纯客户端目录在自动模式下回退为 direct
    standalone_dir = tmp_path / "standalone"
    standalone_dir.mkdir()
    standalone_exe = standalone_dir / GAME_EXE_NAME
    standalone_exe.write_bytes(b"")
    assert resolve_launch_target("自动识别", game_exe=standalone_exe) == ("direct", str(standalone_exe.resolve()))
