import unittest
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree
from hourly_activity import bins, render, collect
from unittest.mock import patch

class ActivityTests(unittest.TestCase):
    def test_ist_midnight_and_hours(self):
        a = datetime(2026,12,6,18,29,tzinfo=timezone.utc)
        counts = bins([a,a+timedelta(minutes=1),a+timedelta(minutes=61)])
        self.assertEqual((counts[23],counts[0],counts[1]),(1,1,1))
        self.assertEqual(sum(counts),3)

    def test_zero_svg(self):
        end = datetime(2026,12,6,tzinfo=timezone.utc)
        svg = render([0]*24,end-timedelta(days=7),end,2)
        ElementTree.fromstring(svg)
        self.assertIn("0 commits",svg)
        self.assertIn("Peak hour: None",svg)

    def test_activity_svg(self):
        end = datetime(2026,12,6,tzinfo=timezone.utc)
        svg = render([0]*23+[8],end-timedelta(days=7),end,1)
        ElementTree.fromstring(svg)
        self.assertIn("23:00 IST: 8 commits",svg)

    @patch("hourly_activity.get_pages")
    def test_public_scope_and_deduplication(self, pages):
        start = datetime(2026,12,1,tzinfo=timezone.utc)
        end = start+timedelta(days=7)
        public = dict(private=False,fork=False,owner={"login":"alice"},default_branch="main",size=10,full_name="alice/public")
        item = dict(sha="abc",author={"login":"alice"},commit={"committer":{"date":"2026-12-02T00:00:00Z"}})
        bot = dict(item,sha="bot",author={"login":"github-actions[bot]"})
        pages.side_effect = [[public,dict(public,private=True),dict(public,fork=True)],[item,item,bot]]
        stamps,repos = collect("alice",start,end,"test-token")
        self.assertEqual((len(stamps),repos,pages.call_count),(1,1,2))
