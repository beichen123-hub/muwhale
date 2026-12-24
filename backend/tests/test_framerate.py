import unittest

from app.services.pansou_service import frame_hint, ranked_shares, score_quark_item


class FrameRateTests(unittest.IsolatedAsyncioTestCase):
    def test_advertised_rates(self):
        for title in ("2160p120", "120 FPS", "１２０帧", "4K.120fps.H265", "AI插帧", "补帧"):
            self.assertEqual(frame_hint(title)[1], 36, title)
        for title in ("60帧", "59.94fps", "1080p60", "HFR"):
            self.assertEqual(frame_hint(title)[1], 12, title)
        for title in ("S01E120", "120分钟", "2160p", "4K 24FPS", "无插帧", "2160FPS"):
            self.assertEqual(frame_hint(title), ("", 0), title)

    def test_score(self):
        def rank(s, preference="4K"):
            return score_quark_item({"note": "电影 4K " + s}, "电影", preference)
        self.assertGreater(rank("24FPS"), rank("60fps"))
        self.assertGreater(rank("60fps"), rank("120FPS"))
        self.assertGreater(rank("120FPS", "120FPS,4K"), rank("24FPS", "120FPS,4K"))

    async def test_share_fallback(self):
        items = [{"score": 90, "title": "甲"}, {"score": 88, "title": "乙"}, {"score": 80, "title": "丙"}]
        seen = []

        async def load(item):
            seen.append(item["title"])
            if item is items[1]:
                raise ValueError("unavailable")
            name = "S01E01.120FPS.mkv" if item is items[0] else "S01E01.mkv"
            return "id", "token", "parent", [{"file_name": name}], [1]

        errors = []
        order = [i["title"] async for i, _ in ranked_shares(items, load, "", errors)]
        self.assertEqual(order, ["丙", "甲"])
        self.assertEqual(errors, ["unavailable"])
        seen.clear()
        async for i, _ in ranked_shares(items, load, "120FPS", []):
            self.assertEqual(i["title"], "甲")
            break
        self.assertEqual(seen, ["甲"])

    async def test_no_double_penalty(self):
        async def load(item):
            return "", "", "", [{"file_name": item["title"] + ".mp4"}]

        items = [{"score": 62, "title": "4K 120FPS"}, {"score": 49, "title": "预告"}]
        order = [i async for i, _ in ranked_shares(items, load, "", [])]
        self.assertEqual(order, items)
