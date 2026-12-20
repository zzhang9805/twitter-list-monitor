import os
import unittest
from unittest.mock import Mock, patch

from config_loader import ConfigError, load_env_config, merge_configs, validate_config
from twitter_api import TwitterAPI, TwitterAPIError


class ListMonitorTest(unittest.TestCase):
    @patch.dict(os.environ, {"LIST_MONITOR_BLIPBIRD_KEY": " fresh "}, clear=True)
    def test_four_read_paths_share_the_selected_host_only(self):
        config = merge_configs({"twitter": {"list_ids": ["12"]},
                                "openrouter": {"api_key": "mock"}}, load_env_config())
        validate_config(config)
        api = TwitterAPI("old", delay_seconds=0, blipbird_key=config["twitter"]["blipbird_key"])
        self.assertEqual(api.session.headers["X-API-Key"], "fresh")
        payloads = [
            {"members": [{"userName": "demo"}]},
            {"data": {"tweets": [{"id": "1"}, {"id": "2"}], "pin_tweet": {"id": "3"}}},
            {"tweets": [{"id": "1"}]}, {"article": {"title": "post"}},
        ]
        with patch.object(api.session, "request", side_effect=[
            Mock(status_code=200, json=Mock(return_value=p)) for p in payloads
        ]) as request:
            self.assertEqual(api.get_list_members("12"), payloads[0]["members"])
            self.assertEqual(api.get_user_tweets("demo", 1), [{"id": "1"}])
            self.assertEqual(api.get_tweets_by_ids(["1"]), payloads[2]["tweets"])
            self.assertEqual(api.get_article("1"), payloads[3]["article"])
        paths = ["list/members", "user/last_tweets", "tweets", "article"]
        self.assertEqual([c.kwargs["url"] for c in request.call_args_list],
                         ["https://api.blipbird.com/twitter/" + path for path in paths])
        self.assertTrue(all(not c.kwargs["allow_redirects"] for c in request.call_args_list))
        self.assertEqual(request.call_args_list[1].kwargs["params"], {"userName": "demo"})

    def test_blank_key_keeps_the_legacy_session_separate(self):
        legacy = TwitterAPI("old", blipbird_key="  ")
        self.assertEqual(legacy.session.headers["X-API-Key"], "old")
        with patch.object(legacy.session, "request", return_value=Mock(status_code=410)) as send:
            with self.assertRaises(TwitterAPIError):
                legacy.get_list_members("12")
            send.assert_called_once()
            self.assertEqual(send.call_args.kwargs["url"], "https://api.twitterapi.io/twitter/list/members")

    def test_redirect_is_terminal(self):
        api = TwitterAPI("old", blipbird_key="new")
        with patch.object(api.session, "request", return_value=Mock(status_code=302)) as send:
            with self.assertRaises(TwitterAPIError):
                api.get_user_tweets("demo")
            send.assert_called_once()
            self.assertFalse(send.call_args.kwargs["allow_redirects"])

    def test_missing_credentials(self):
        with self.assertRaises(ConfigError):
            validate_config({"twitter": {"list_ids": ["12"]}, "openrouter": {"api_key": "mock"}})
