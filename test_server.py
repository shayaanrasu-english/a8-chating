from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from server import GROUP_ROOM_ID, create_server


class ChatServerTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmpdir.name) / "test_chat.db"
        self.server, _ = create_server(host="127.0.0.1", port=0, db_path=db_path)
        self.port = self.server.server_address[1]
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(self, method: str, path: str, body=None, token: str | None = None):
        url = f"http://127.0.0.1:{self.port}{path}"
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw) if raw else {}

    def test_users_endpoint_lists_all_six_test_users(self):
        status, data = self._request("GET", "/api/users")
        self.assertEqual(status, 200)
        usernames = [u["username"] for u in data["users"]]
        self.assertEqual(
            usernames,
            [
                "nishmal.yu.m",
                "shayaan.shan66472.gameing",
                "ik sangeesh",
                "i k rangeesh",
                "k. jeya lakshmi",
                "kanaga rasu rasu",
            ],
        )

    def test_network_endpoint_returns_port_and_urls(self):
        self.server.mdns_host = "superusageona8wifi.local"
        status, data = self._request("GET", "/api/network")
        self.assertEqual(status, 200)
        self.assertEqual(data["port"], self.port)
        self.assertEqual(data["mdns_host"], "superusageona8wifi.local")
        self.assertIn("lan_urls", data)
        self.assertEqual(data["lan_urls"][0], f"http://superusageona8wifi.local:{self.port}")

    def test_passwordless_signin_all_accounts_and_reject_unknown_user(self):
        for uname in (
            "nishmal.yu.m",
            "shayaan.shan66472.gameing",
            "IK Sangeesh",
            "i k rangeesh",
            "K. Jeya Lakshmi",
            "kanaga rasu rasu",
        ):
            status, data = self._request("POST", "/api/login", {"username": uname})
            self.assertEqual(status, 200)
            self.assertEqual(data["user"]["username"], uname.lower())
            self.assertTrue(data["token"])

        bad_status, bad_data = self._request("POST", "/api/login", {"username": "stranger"})
        self.assertEqual(bad_status, 401)
        self.assertIn("Unknown test user", bad_data["error"])

    def test_unauthenticated_messages_rejected(self):
        status, _ = self._request("GET", "/api/messages")
        self.assertEqual(status, 401)

    def test_send_and_receive_direct_and_group_messages(self):
        _, u1 = self._request("POST", "/api/login", {"username": "nishmal.yu.m"})
        _, u2 = self._request("POST", "/api/login", {"username": "ik sangeesh"})
        _, u3 = self._request("POST", "/api/login", {"username": "kanaga rasu rasu"})

        # Direct message u1 -> u2
        status, sent = self._request(
            "POST",
            "/api/messages",
            {"recipient": "ik sangeesh", "body": "Hi Sangeesh!"},
            token=u1["token"],
        )
        self.assertEqual(status, 201)
        self.assertEqual(sent["message"]["body"], "Hi Sangeesh!")

        # Group message u3 -> everyone
        g_status, g_sent = self._request(
            "POST",
            "/api/messages",
            {"recipient": GROUP_ROOM_ID, "body": "Hello family!"},
            token=u3["token"],
        )
        self.assertEqual(g_status, 201)
        self.assertEqual(g_sent["message"]["recipient"], GROUP_ROOM_ID)

        # u2 sees DM from u1 when querying DM, and group message when querying everyone
        _, dm_inbox = self._request("GET", "/api/messages?with=nishmal.yu.m", token=u2["token"])
        self.assertEqual([m["body"] for m in dm_inbox["messages"]], ["Hi Sangeesh!"])

        _, group_inbox = self._request("GET", f"/api/messages?with={GROUP_ROOM_ID}", token=u2["token"])
        self.assertEqual([m["body"] for m in group_inbox["messages"]], ["Hello family!"])

    def test_logout_invalidates_token(self):
        _, u1 = self._request("POST", "/api/login", {"username": "k. jeya lakshmi"})
        status, _ = self._request("POST", "/api/logout", token=u1["token"])
        self.assertEqual(status, 200)

        me_status, _ = self._request("GET", "/api/me", token=u1["token"])
        self.assertEqual(me_status, 401)

    def test_sse_delivers_live_group_and_dm_events(self):
        _, u1 = self._request("POST", "/api/login", {"username": "i k rangeesh"})
        _, u2 = self._request("POST", "/api/login", {"username": "shayaan.shan66472.gameing"})

        sse_url = f"http://127.0.0.1:{self.port}/api/events?token={u2['token']}"
        received = []
        ready = threading.Event()

        def listen():
            with self.opener.open(sse_url, timeout=5) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8").strip()
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        received.append(event)
                        if event.get("type") == "presence":
                            ready.set()
                        if len([e for e in received if e.get("type") == "message"]) >= 2:
                            break

        t = threading.Thread(target=listen, daemon=True)
        t.start()
        self.assertTrue(ready.wait(timeout=3))

        self._request(
            "POST",
            "/api/messages",
            {"recipient": "shayaan.shan66472.gameing", "body": "DM ping"},
            token=u1["token"],
        )
        self._request(
            "POST",
            "/api/messages",
            {"recipient": GROUP_ROOM_ID, "body": "Group ping"},
            token=u1["token"],
        )
        t.join(timeout=3)
        msg_events = [e for e in received if e.get("type") == "message"]
        self.assertEqual([e["message"]["body"] for e in msg_events], ["DM ping", "Group ping"])


if __name__ == "__main__":
    unittest.main()
