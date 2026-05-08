"""Focused integration checks for image library + send_image_attachment flow."""

import io
import shutil
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from db import init_db
from config.settings import Settings
from agent.handler import AgentHandler
from agent.tools import ALL_TOOLS
from server.app import create_app
from starlette.testclient import TestClient


def _ok(name: str):
    print(f"OK {name}")


def _fail(name: str, detail: str = ""):
    msg = f"FAIL {name}" + (f" -- {detail}" if detail else "")
    print(msg)
    raise AssertionError(msg)


def _check(name: str, condition: bool, detail: str = ""):
    if condition:
        _ok(name)
    else:
        _fail(name, detail)


def main():
    temp_root = Path(tempfile.mkdtemp(prefix="whatsbot_library_test_"))
    try:
        # Isolated DB
        db_path = temp_root / "storages" / "whatsbot.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        init_db(db_path)

        settings = Settings()
        settings.data_dir = temp_root
        settings.logs_dir = temp_root / "logs"
        settings.logs_dir.mkdir(parents=True, exist_ok=True)
        settings["auto_reply"] = True
        settings["message_batch_delay"] = 0
        settings.save()

        mock_gowa_manager = MagicMock()
        mock_gowa_client = MagicMock()
        mock_gowa_client.send_image = MagicMock(return_value={"results": {"message_id": "mid_img_1"}})
        mock_gowa_client.send_message = MagicMock(return_value={"results": {"message_id": "mid_txt_1"}})
        mock_gowa_client.send_chat_presence = MagicMock(return_value=None)
        mock_gowa_client.stop_chat_presence = MagicMock(return_value=None)
        mock_gowa_client.mark_as_read = MagicMock(return_value=None)
        mock_gowa_client.is_chat_archived = MagicMock(return_value=False)
        mock_gowa_client.can_bot_send_in_group = MagicMock(return_value=True)

        agent_handler = AgentHandler(
            api_key="fake-non-empty-key",
            system_prompt="Teste",
            model="openai/gpt-4o-mini",
        )

        app = create_app(
            settings=settings,
            gowa_manager=mock_gowa_manager,
            gowa_client=mock_gowa_client,
            agent_handler=agent_handler,
        )

        @asynccontextmanager
        async def _noop_lifespan(_app):
            yield

        app.router.lifespan_context = _noop_lifespan
        client = TestClient(app, raise_server_exceptions=False)

        # 1) Upload library image
        fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 120
        r = client.post(
            "/api/upload-library-image",
            data={"label": "Combo Premium", "description": "Oferta principal"},
            files={"file": ("combo.png", io.BytesIO(fake_png), "image/png")},
        )
        _check("POST /api/upload-library-image -> 200", r.status_code == 200, str(r.text))
        _check("POST /api/upload-library-image -> ok", r.json().get("ok") is True, str(r.json()))

        # 2) List and verify normalized label
        r = client.get("/api/library-images")
        _check("GET /api/library-images -> 200", r.status_code == 200, str(r.text))
        payload = r.json().get("data", [])
        _check("GET /api/library-images -> has item", len(payload) >= 1)
        _check("label normalized", payload[0].get("label") == "combo-premium", str(payload[0]))

        # 3) Send by label endpoint
        r = client.post(
            "/api/library-images/send",
            json={"phone": "5511999990001", "image_label": "combo-premium", "message": "Segue imagem"},
        )
        _check("POST /api/library-images/send -> 200", r.status_code == 200, str(r.text))
        _check("POST /api/library-images/send -> ok", r.json().get("ok") is True, str(r.json()))
        _check("gowa.send_image called", mock_gowa_client.send_image.called)

        # 4) Tool registration contract
        tool_names = [t.get("function", {}).get("name") for t in ALL_TOOLS]
        _check("send_image_attachment tool registered", "send_image_attachment" in tool_names)

        print("RESULT: library feature checks passed")
        return 0
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
