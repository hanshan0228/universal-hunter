import os
import sys
import unittest
import sqlite3
import tempfile
import json
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Point DB_PATH to a temporary database for test isolation
test_dir = tempfile.TemporaryDirectory()
os.environ['UNIVERSAL_HUNTER_DB_PATH'] = os.path.join(test_dir.name, 'test_history.db')

import scripts.db as hunter_db


class TestUniversalHunterDB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hunter_db.init_db()

    @classmethod
    def tearDownClass(cls):
        test_dir.cleanup()

    def setUp(self):
        conn = hunter_db.get_db()
        try:
            conn.execute("DELETE FROM interactions")
            conn.execute("DELETE FROM keyword_logs")
            conn.execute("DELETE FROM leads")
            conn.commit()
        finally:
            conn.close()

    def test_clean_url(self):
        self.assertEqual(
            hunter_db.clean_url_str("https://reddit.com/r/tiktokads/comments/123/title/?utm_source=share#cmt_456/"),
            "https://reddit.com/r/tiktokads/comments/123/title"
        )
        self.assertEqual(
            hunter_db.clean_url_str("https://news.ycombinator.com/item?id=44001122"),
            "https://news.ycombinator.com/item?id=44001122"
        )
        self.assertEqual(hunter_db.clean_url_str(""), "")

    def test_log_interaction_arg_parsing_and_isolation(self):
        # 1. 8-args call: default routing 'bio_routing', empty target_user
        hunter_db.log_interaction("niche_a", "reddit", 1, "https://reddit.com/post_1", "reply", "snippet 1")
        conn = hunter_db.get_db()
        r = conn.execute("SELECT * FROM interactions WHERE niche='niche_a'").fetchone()
        self.assertIsNotNone(r)
        self.assertEqual(r["target_user"], "")
        self.assertEqual(r["routing_mode"], "bio_routing")

        # 2. Multi-niche URL isolation: niche_b can interact with the same URL without collision
        hunter_db.log_interaction("niche_b", "reddit", 1, "https://reddit.com/post_1", "reply", "snippet 2", "user_b", "profile_only")
        r2 = conn.execute("SELECT * FROM interactions WHERE niche='niche_b'").fetchone()
        self.assertIsNotNone(r2)
        self.assertEqual(r2["target_user"], "user_b")
        self.assertEqual(r2["routing_mode"], "profile_only")

        # 3. Multi-hook direct link routing support
        hunter_db.log_interaction("tiktok_agency", "reddit", 1, "https://reddit.com/post_multi", "reply", "snippet dual", "user_c", "multi_hook")
        r3 = conn.execute("SELECT * FROM interactions WHERE niche='tiktok_agency'").fetchone()
        self.assertIsNotNone(r3)
        self.assertEqual(r3["routing_mode"], "multi_hook")
        conn.close()

    def test_check_karma_gate(self):
        # Commercial subreddits < 50 karma
        with patch('builtins.print') as mock_print:
            hunter_db.check_karma_gate(10, "/r/tiktokads/")
            data = json.loads(mock_print.call_args[0][0])
            self.assertFalse(data["allowed"])
            self.assertEqual(data["clean_subreddit"], "tiktokads")

            hunter_db.check_karma_gate(10, "https://reddit.com/r/dropship/comments/123")
            data2 = json.loads(mock_print.call_args[0][0])
            self.assertFalse(data2["allowed"])
            self.assertEqual(data2["clean_subreddit"], "dropship")

            # Commercial sub with >= 50 karma
            hunter_db.check_karma_gate(60, "tiktokads")
            data3 = json.loads(mock_print.call_args[0][0])
            self.assertTrue(data3["allowed"])

            # Non-commercial sub with low karma
            hunter_db.check_karma_gate(5, "golfcarts")
            data4 = json.loads(mock_print.call_args[0][0])
            self.assertTrue(data4["allowed"])

    def test_multilingual_jaccard_similarity(self):
        # English
        hunter_db.log_interaction("niche_en", "reddit", 1, "https://reddit.com/1", "reply", "Agency accounts bypass daily spend cap holds.")
        with patch('builtins.print') as mock_print:
            hunter_db.check_similarity("Agency accounts bypass the daily spend cap holds.", "niche_en")
            data = json.loads(mock_print.call_args[0][0])
            self.assertFalse(data["allowed"])
            self.assertGreaterEqual(data["max_similarity"], 0.50)

        # Chinese / CJK
        hunter_db.log_interaction("niche_cn", "reddit", 1, "https://reddit.com/2", "reply", "求梯子，请问现在还有能用的稳定节点推荐吗")
        with patch('builtins.print') as mock_print:
            hunter_db.check_similarity("求梯子，请问现在还有能用的靠谱节点推荐吗", "niche_cn")
            data = json.loads(mock_print.call_args[0][0])
            self.assertFalse(data["allowed"])
            self.assertGreaterEqual(data["max_similarity"], 0.50)

            hunter_db.check_similarity("今天天气不错，适合出去跑步锻炼身体", "niche_cn")
            data2 = json.loads(mock_print.call_args[0][0])
            self.assertTrue(data2["allowed"])

    def test_keyword_case_insensitivity(self):
        hunter_db.log_keyword("TikTok Agency Account", "test_niche")
        with patch('builtins.print') as mock_print:
            hunter_db.check_keyword("tiktok agency account", "test_niche")
            data = json.loads(mock_print.call_args[0][0])
            self.assertTrue(data["used_last_24h"])

    def test_dm_and_reply_coexistence_and_routing_modes(self):
        # 1. Log a public reply with direct_link
        hunter_db.log_interaction("niche_dm", "reddit", 1, "https://reddit.com/post_dm_1", "reply", "Check this link", "user_1", "direct_link")
        
        # 2. Log a private DM on the SAME post/author with inbound_dm
        hunter_db.log_interaction("niche_dm", "reddit", 1, "https://reddit.com/post_dm_1", "dm", "Here is your sheet", "user_1", "inbound_dm")
        
        conn = hunter_db.get_db()
        rows = conn.execute("SELECT action, routing_mode FROM interactions WHERE niche='niche_dm'").fetchall()
        self.assertEqual(len(rows), 2)
        actions = {r["action"] for r in rows}
        self.assertIn("reply", actions)
        self.assertIn("dm", actions)
        conn.close()

        # 3. Check stats breakdown
        with patch('builtins.print') as mock_print:
            hunter_db.stats("niche_dm")
            st = json.loads(mock_print.call_args[0][0])
            self.assertEqual(st["replies_today"], 1)
            self.assertEqual(st["dms_today"], 1)
            self.assertEqual(st["total_interactions"], 2)
            self.assertEqual(st["by_routing_mode"]["direct_link"], 1)
            self.assertEqual(st["by_routing_mode"]["inbound_dm"], 1)

        # 4. Check duplicate reply prevention
        with patch('builtins.print') as mock_print:
            hunter_db.check_url("https://reddit.com/post_dm_1", "niche_dm", "reply")
            ck = json.loads(mock_print.call_args[0][0])
            self.assertTrue(ck["duplicate"])

    def test_karma_gate_critical_and_high_risk(self):
        with patch('builtins.print') as mock_print:
            hunter_db.check_karma_gate("10", "TikTokAds")
            data = json.loads(mock_print.call_args[0][0])
            self.assertFalse(data["allowed"])
            self.assertTrue(data.get("is_critical"))
            self.assertIn("CRITICAL 极危门禁", data["reason"])

        with patch('builtins.print') as mock_print:
            hunter_db.check_karma_gate("10", "dropship")
            data = json.loads(mock_print.call_args[0][0])
            self.assertFalse(data["allowed"])
            self.assertFalse(data.get("is_critical"))

        with patch('builtins.print') as mock_print:
            hunter_db.check_karma_gate("60", "TikTokAds")
            data = json.loads(mock_print.call_args[0][0])
            self.assertTrue(data["allowed"])

    def test_humanize_and_strip_solicitation(self):
        from scripts.humanize import humanize_text, strip_ai_solicitation, strip_bio_hooks
        raw = "Agency accounts bypass threshold holds. Let me know if you need any help!"
        cleaned = strip_ai_solicitation(raw)
        self.assertEqual(cleaned, "Agency accounts bypass threshold holds.")

        raw_bio = "Here is the calculation. Pinned a breakdown on my profile."
        cleaned_bio = strip_bio_hooks(raw_bio)
        self.assertNotIn("pinned a breakdown", cleaned_bio.lower())

        humanized = humanize_text(raw, lowercase_prob=1.0, strip_period_prob=1.0, contractions_prob=0.0, seed=42)
        self.assertTrue(humanized.startswith("a"))
        self.assertFalse(humanized.endswith("."))

    @patch("urllib.request.urlopen")
    def test_bio_readiness_check(self, mock_urlopen):
        from scripts.bio_checker import check_reddit_bio
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = json.dumps({
            "data": {
                "name": "tester",
                "link_karma": 100,
                "comment_karma": 60,
                "total_karma": 160,
                "subreddit": {
                    "public_description": "Verified TikTok Ads whitelist guides pinned."
                }
            }
        }).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        res = check_reddit_bio("tester")
        self.assertTrue(res["bio_ready"])
        self.assertTrue(res["routing_allowed"])

    @patch("urllib.request.urlopen")
    def test_visibility_inspection(self, mock_urlopen):
        from scripts.visibility import check_reddit_visibility
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b"""
        <html>
            <body>
                <div class="comment" thingid="t1_c999" id="t1_c999">
                    <p>Live comment content</p>
                </div>
            </body>
        </html>
        """
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        res = check_reddit_visibility("https://reddit.com/r/test/comments/123", "c999")
        self.assertTrue(res["visible"])
        self.assertEqual(res["status"], "VISIBLE")

    def test_intent_filter_rejects_threads_and_accepts_buyers(self):
        from scripts.intent_filter import score_post

        # Reject educational comparison thread (@jithinraajiv case)
        thread_text = "1/ Kit vs beehiiv vs MailerLite: which newsletter platform should a solo creator pick? I compared free plans, when you start paying, and how each lets you make money. Thread 🧵"
        v_thread = score_post(thread_text, platform="x")
        self.assertFalse(v_thread["qualified"])
        self.assertEqual(v_thread["intent_score"], 0)
        self.assertEqual(v_thread["rejected_reason"], "educational_thread_or_listicle")

        # Reject self promo & negative keywords & empty input
        v_promo = score_post("New issue is out! Subscribe to my newsletter on AI tools.", platform="x")
        self.assertFalse(v_promo["qualified"])
        v_neg = score_post("Looking for a Substack alternative? Check out my airdrop giveaway!", negative_keywords=["giveaway"], platform="x")
        self.assertFalse(v_neg["qualified"])
        v_empty = score_post("", "")
        self.assertFalse(v_empty["qualified"])

        # Accept real buyer question (@davidcafor case)
        buyer_text = "I want to turn this into a free monthly newsletter, zero monetization. What’s the go-to platform these days? Is Mailchimp even still a thing to consider?"
        v_buyer = score_post(buyer_text, platform="x")
        self.assertTrue(v_buyer["qualified"])
        self.assertGreaterEqual(v_buyer["intent_score"], 60)
        self.assertIn(v_buyer["recommended_mode"], ("bio_routing", "inbound_dm"))

        # Reject off-topic post when required_terms provided
        v_off = score_post(
            "Ask HN: What are you using for an IDE these days? Looking for a Cursor alternative.",
            platform="hackernews",
            required_terms=["substack", "beehiiv", "newsletter"],
        )
        self.assertFalse(v_off["qualified"])
        self.assertEqual(v_off["rejected_reason"], "off_topic")

    def test_rate_limit_cooldown_and_daily_cap(self):
        # Empty DB -> allowed
        res0 = hunter_db.check_rate_limit("beehiiv_x", "x", emit=False)
        self.assertTrue(res0["allowed"])

        # Log 1 reply -> hourly cooldown blocks immediate second reply
        hunter_db.log_interaction("beehiiv_x", "x", 1, "https://x.com/u/status/1", "reply", "first reply", "u", "bio_routing")
        res1 = hunter_db.check_rate_limit("beehiiv_x", "x", cooldown_minutes=60, daily_limit=5, emit=False)
        self.assertFalse(res1["allowed"])
        self.assertGreater(res1["wait_seconds"], 0)

        # Zero cooldown allows up to daily_limit, then blocks
        res2 = hunter_db.check_rate_limit("beehiiv_x", "x", cooldown_minutes=0, daily_limit=1, emit=False)
        self.assertFalse(res2["allowed"])
        self.assertIn("Daily reply limit reached", res2["reason"])

        res3 = hunter_db.check_rate_limit("beehiiv_x", "x", cooldown_minutes=0, daily_limit=5, emit=False)
        self.assertTrue(res3["allowed"])

    def test_rolling_link_ratio_downgrade_and_maturity(self):
        # X consecutive link guard
        hunter_db.log_interaction("beehiiv_x", "x", 1, "https://x.com/u/status/10", "reply", "check https://example.com", "u1", "direct_link")
        res_x = hunter_db.check_rolling_link_ratio(
            "beehiiv_x",
            "x",
            max_ratio=0.50,
            window=10,
            candidate_text="try [Beehiiv](https://www.beehiiv.com/?via=d7w5zklakz) today",
            site_name="Beehiiv",
            emit=False,
        )
        self.assertFalse(res_x["allowed"])
        self.assertEqual(res_x["recommended_mode"], "brand_search")
        self.assertNotIn("https://", res_x["downgraded_text"])
        self.assertIn("Beehiiv", res_x["downgraded_text"])

        # Rolling ratio > 20% guard on reddit
        res_r = hunter_db.check_rolling_link_ratio(
            "niche_ratio",
            "reddit",
            max_ratio=0.20,
            window=10,
            candidate_text="here is https://example.com",
            site_name="ExampleTool",
            emit=False,
        )
        # 1 / 1 = 100% > 20%
        self.assertFalse(res_r["allowed"])
        self.assertIn("ExampleTool", res_r["downgraded_text"])

        # Maturity tiers including boundary/negative values
        self.assertEqual(hunter_db.check_maturity(-5, emit=False)["tier"], "COLD")
        self.assertEqual(hunter_db.check_maturity(0, emit=False)["tier"], "COLD")
        self.assertEqual(hunter_db.check_maturity(25, emit=False)["tier"], "WARMING")
        self.assertEqual(hunter_db.check_maturity(120, emit=False)["tier"], "MATURE")

    @patch("urllib.request.urlopen")
    def test_radar_scan_and_lead_status_sync(self, mock_urlopen):
        from scripts.radar import scan_reddit_leads

        atom_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>Substack alternative? Looking for a newsletter platform without 10% fee</title>
            <link href="https://www.reddit.com/r/Newsletters/comments/abc123/substack_alt/?utm_source=rss" />
            <author><name>/u/founder_a</name></author>
            <content>Should I switch from Substack to Beehiiv or Kit? Mailchimp is too expensive.</content>
            <updated>2026-12-08T10:00:00Z</updated>
          </entry>
          <entry>
            <title>1/ Kit vs beehiiv vs MailerLite: I compared them all. Thread</title>
            <link href="https://www.reddit.com/r/Newsletters/comments/def456/thread/" />
            <author><name>/u/promo_b</name></author>
            <content>Here are 5 reasons to subscribe to my newsletter.</content>
            <updated>2026-12-08T10:05:00Z</updated>
          </entry>
        </feed>
        """
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = atom_xml
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        res = scan_reddit_leads(subreddits=["Newsletters"], keywords=[], limit=10, niche="beehiiv_test")
        self.assertEqual(res["scanned_count"], 2)
        self.assertEqual(res["qualified_count"], 1)
        self.assertEqual(res["saved_to_db"], 1)
        self.assertEqual(res["leads"][0]["url"], "https://www.reddit.com/r/Newsletters/comments/abc123/substack_alt")

        pending = hunter_db.list_leads("beehiiv_test", status="new", emit=False)
        self.assertEqual(pending["count"], 1)

        # Logging reply automatically marks lead as replied
        hunter_db.log_interaction(
            "beehiiv_test",
            "reddit",
            1,
            "https://www.reddit.com/r/Newsletters/comments/abc123/substack_alt",
            "reply",
            "we switched from substack to beehiiv and saved the 10% cut",
            "founder_a",
            "bio_routing",
        )
        pending_after = hunter_db.list_leads("beehiiv_test", status="new", emit=False)
        self.assertEqual(pending_after["count"], 0)
        replied_list = hunter_db.list_leads("beehiiv_test", status="replied", emit=False)
        self.assertEqual(replied_list["count"], 1)

    @patch("urllib.request.urlopen")
    def test_barnacle_url_clean_serp_parse_and_archive_filter(self, mock_urlopen):
        from scripts.barnacle import clean_reddit_url, hunt_barnacle

        self.assertEqual(
            clean_reddit_url("https://old.reddit.com/r/Substack/comments/xyz789/best_alt/?utm_medium=web"),
            "https://www.reddit.com/r/Substack/comments/xyz789/best_alt",
        )
        self.assertEqual(
            clean_reddit_url("https://redd.it/abc999"),
            "https://www.reddit.com/comments/abc999",
        )

        serp_html = b"""
        <html><body>
          <a href="/url?q=https://www.reddit.com/r/Newsletters/comments/live111/substack_vs_beehiiv/&amp;sa=U"><h3>Substack vs Beehiiv: which one should I use?</h3></a>
          <a href="/url?q=https://www.reddit.com/r/Newsletters/comments/arch222/old_locked_post/&amp;sa=U"><h3>Best newsletter platform</h3></a>
        </body></html>
        """
        live_json = json.dumps([{"data": {"children": [{"data": {"archived": False, "locked": False, "num_comments": 14, "score": 32}}]}}]).encode("utf-8")
        arch_json = json.dumps([{"data": {"children": [{"data": {"archived": True, "locked": False, "num_comments": 40, "score": 90}}]}}]).encode("utf-8")

        def side_effect(req, timeout=8):
            u = req.full_url if hasattr(req, "full_url") else str(req)
            m = MagicMock()
            m.status = 200
            if "google.com/search" in u:
                m.read.return_value = serp_html
            elif "live111" in u:
                m.read.return_value = live_json
            else:
                m.read.return_value = arch_json
            cm = MagicMock()
            cm.__enter__.return_value = m
            return cm

        mock_urlopen.side_effect = side_effect

        res = hunt_barnacle("substack vs beehiiv", niche="beehiiv_barnacle", max_results=5, check_health=True)
        self.assertEqual(res["found_count"], 2)
        self.assertEqual(res["qualified_count"], 1)
        self.assertEqual(res["skipped_count"], 1)
        self.assertEqual(res["targets"][0]["url"], "https://www.reddit.com/r/Newsletters/comments/live111/substack_vs_beehiiv")
        self.assertEqual(res["targets"][0]["health_status"], "ACTIVE")

    def test_load_niche_config_all_niches(self):
        from scripts.radar import load_niche_config

        bx = load_niche_config("beehiiv_x")
        self.assertTrue(bx["exists"])
        self.assertEqual(bx["target_platform"], "x")
        self.assertEqual(bx["max_daily_limit"], 5)
        self.assertIn("newsletter", bx["target_subreddits"])
        self.assertIn("beehiiv", bx["topic_terms"])
        self.assertIn("substack alternative", bx["keywords_flat"])
        self.assertIn("hiring", bx["negative_keywords"])

        ta = load_niche_config("tiktok_agency")
        self.assertTrue(ta["exists"])
        self.assertEqual(ta["routing_mode"], "adaptive")
        self.assertIn("tiktokads", ta["target_subreddits"])
        self.assertIn("tiktok agency account", ta["keywords_flat"])
        self.assertIn("adblock", ta["negative_keywords"])

        ff = load_niche_config("fairway_fort")
        self.assertTrue(ff["exists"])
        self.assertIn("golfcarts", ff["target_subreddits"])
        self.assertIn("golf cart vin lookup", ff["keywords_flat"])

        jms = load_niche_config("justmysocks")
        self.assertTrue(jms["exists"])
        self.assertIn("dumbclub", jms["target_subreddits"])
        self.assertIn("best vpn for china", jms["keywords_flat"])

        missing = load_niche_config("nonexistent_niche")
        self.assertFalse(missing["exists"])

    @patch("urllib.request.urlopen")
    def test_hackernews_algolia_radar_integration(self, mock_urlopen):
        from scripts.radar import scan_reddit_leads

        hn_payload = json.dumps({
            "hits": [
                {
                    "objectID": "44001122",
                    "title": "Ask HN: Substack alternative without 10% fee? Which platform should I use?",
                    "author": "indie_founder",
                    "story_text": "Moving off Mailchimp too, pricing got too expensive for a free newsletter.",
                    "created_at": "2026-12-08T05:00:00Z",
                    "points": 18,
                    "num_comments": 9,
                },
                {
                    "objectID": "44001133",
                    "title": "Show HN: I built a newsletter tool in Rust",
                    "author": "maker_x",
                    "story_text": "Check out my new app.",
                    "created_at": "2026-12-08T04:00:00Z",
                    "points": 5,
                    "num_comments": 1,
                },
            ]
        }).encode("utf-8")

        atom_empty = b'<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"></feed>'

        def side_effect(req, timeout=8):
            u = req.full_url if hasattr(req, "full_url") else str(req)
            m = MagicMock()
            m.status = 200
            m.read.return_value = hn_payload if "hn.algolia.com" in u else atom_empty
            cm = MagicMock()
            cm.__enter__.return_value = m
            return cm

        mock_urlopen.side_effect = side_effect

        res = scan_reddit_leads(
            subreddits=[],
            keywords=["substack alternative"],
            limit=10,
            niche="beehiiv_hn",
            include_hn=True,
        )
        self.assertEqual(res["scanned_count"], 2)
        self.assertEqual(res["qualified_count"], 1)
        self.assertEqual(res["leads"][0]["platform"], "hackernews")
        self.assertEqual(res["leads"][0]["url"], "https://news.ycombinator.com/item?id=44001122")

    @patch("urllib.request.urlopen")
    def test_run_hunt_end_to_end(self, mock_urlopen):
        from scripts.radar import run_hunt

        atom_sub = b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>Looking for a Substack alternative or Beehiiv recommendation</title>
            <link href="https://www.reddit.com/r/Newsletters/comments/hunt01/substack_alt/" />
            <author><name>/u/creator1</name></author>
            <content>Should I switch from Substack? 10% fee is hurting margins.</content>
            <updated>2026-12-08T09:00:00Z</updated>
          </entry>
          <entry>
            <title>Hiring a newsletter writer - paid job</title>
            <link href="https://www.reddit.com/r/Newsletters/comments/hunt02/hiring/" />
            <author><name>/u/recruiter</name></author>
            <content>Looking to hire someone full time.</content>
            <updated>2026-12-08T09:05:00Z</updated>
          </entry>
        </feed>
        """
        hn_empty = json.dumps({"hits": []}).encode("utf-8")

        def side_effect(req, timeout=8):
            u = req.full_url if hasattr(req, "full_url") else str(req)
            m = MagicMock()
            m.status = 200
            m.read.return_value = hn_empty if "hn.algolia.com" in u else atom_sub
            cm = MagicMock()
            cm.__enter__.return_value = m
            return cm

        mock_urlopen.side_effect = side_effect

        res = run_hunt("beehiiv_x", max_keywords=2, limit=5, include_barnacle=False, include_hn=True)
        self.assertEqual(res["niche"], "beehiiv_x")
        self.assertTrue(res["rate_limit"]["allowed"])
        self.assertEqual(res["rate_limit"]["daily_limit"], 5)
        self.assertEqual(res["radar_summary"]["qualified_count"], 1)
        self.assertEqual(len(res["top_leads"]), 1)
        self.assertEqual(res["top_leads"][0]["url"], "https://www.reddit.com/r/Newsletters/comments/hunt01/substack_alt")


if __name__ == '__main__':
    unittest.main()
