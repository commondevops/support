import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

WORKFLOW = yaml.safe_load(Path('.github/workflows/discord-support.yml').read_text())
CODE = WORKFLOW['jobs']['publish']['steps'][0]['run']


class Publisher(unittest.TestCase):
    def setUp(self):
        self.issue = dict(number=8, id=555, title='Example problem', state='open',
                          url='https://api.github.com/repos/commondevops/support/issues/8',
                          labels=[], body='sensitive ticket text')
        self.posts, self.comments, self.recent = [], [], []

    def mock(self, request, timeout):
        body = json.loads(request.data) if request.data else None
        if 'discord.com/' in request.full_url:
            self.assertFalse(request.has_header('Authorization'))
            self.posts.append(body)
            result = {'channel_id':'123'}
        elif request.get_method() == 'PATCH':
            self.comments[-1].update(body)
            result = {}
        elif body:
            result = dict(body, id=7, user={'login':'github-actions[bot]'})
            self.comments.append(result)
        elif 'since=' in request.full_url:
            result = self.recent
        elif '/comments?' in request.full_url:
            result = self.comments
        else:
            result = self.issue
        return io.StringIO(json.dumps(result))

    def publish(self, action='opened', title=None):
        with tempfile.NamedTemporaryFile('w') as f:
            json.dump(dict(action=action, issue=dict(self.issue,title=title or self.issue['title'])), f)
            f.flush()
            with patch.dict(os.environ, GITHUB_EVENT_PATH=f.name, GH_TOKEN='fake', TAG='',
                            GITHUB_REPOSITORY='commondevops/support', WEBHOOK='https://discord.com/api/webhooks/12/test'):
                with patch('urllib.request.urlopen', self.mock):
                    exec(CODE, {})

    def test_open_and_repeat(self):
        self.publish()
        with self.assertRaises(SystemExit) as result:
            self.publish()
        self.assertEqual(result.exception.code,0)
        self.assertEqual(len(self.posts),1)
        self.assertEqual(self.posts[0]['thread_name'],'#8 Example problem')
        self.assertNotIn(self.issue['body'],json.dumps(self.posts))

    def test_mentions(self):
        self.issue['title']='@everyone https://example.com'
        self.publish()
        self.assertEqual(self.posts[0]['thread_name'],'#8 Technical support request')
        self.assertEqual(self.posts[0]['allowed_mentions'],{'parse':[]})

    def test_volume(self):
        self.recent=[dict(user={'login':'github-actions[bot]'},body='<!-- commondevops-discord-v1 -->')]*5
        with self.assertRaisesRegex(SystemExit,'volume limit'):
            self.publish()
        self.assertFalse(self.posts)

    def test_label(self):
        with self.assertRaises(SystemExit):
            self.publish('labeled')
        self.issue['labels']=[{'name':'discord-publish'}]
        with self.assertRaises(SystemExit):
            self.publish('labeled','Original title')
        self.assertFalse(self.posts)
        self.publish('labeled')
        self.assertEqual(len(self.posts),1)

    def test_closed(self):
        self.issue['state']='closed'
        with self.assertRaises(SystemExit):
            self.publish()
        self.assertFalse(self.posts)
