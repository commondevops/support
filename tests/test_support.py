import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
from hermes_support.gateway import COMMANDS, Scope, Support
from hermes_support.worker import Pilot


class TestSupport(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.scope = Scope(1, 2, 3, 4, self.path/'stop')
        self.member = Obj(bot=False, roles=[Obj(id=3)])
        self.starter = Obj(webhook_id=4, content='Common DevOps support request #8\n<https://github.com/commondevops/support/issues/8>')
        self.thread = Obj(id=7, guild=Obj(id=1), parent_id=2, locked=False, archived=False,
                          type=discord.ChannelType.public_thread, fetch_message=AsyncMock(return_value=self.starter),
                          send=AsyncMock(return_value=Obj(id=100)))
        self.guild = Obj(fetch_member=AsyncMock(return_value=self.member), fetch_channel=AsyncMock(return_value=self.thread))
        self.client = Obj(get_guild=Mock(return_value=self.guild))
        self.s = Support(self.client, self.scope, self.path/'jobs')
        self.addCleanup(self.s.db.close)
        self.github = Obj(is_open=AsyncMock(return_value=True), read_public_issue=AsyncMock(return_value='Public ticket'),
                          comment=AsyncMock(return_value=42))
        self.model = AsyncMock(return_value='Reviewed answer')
        self.pilot = Pilot(self.s, 8, self.github, self.model)
        self.sequence = 0

    async def do(self, action, actor=9, guild=1):
        self.sequence += 1
        return await self.s.control(Obj(id=self.sequence, guild_id=guild, user=Obj(id=actor, bot=False),
                                  channel_id=7, type=discord.InteractionType.application_command), action)

    async def test_commands(self):
        self.assertEqual([c.name for c in self.s.group().commands], list(COMMANDS))
        await self.do('status')
        await self.do('summarize')
        await self.pilot.run()
        self.model.assert_not_called()
        self.github.is_open.assert_not_called()

    async def test_wrong_role(self):
        self.member.roles = [Obj(id=55, name='Admin')]
        self.member.administrator = True
        for action in COMMANDS:
            with self.assertRaises(PermissionError):
                await self.do(action)
        self.assertIsNone(self.s.ticket(8))

    async def test_scope(self):
        with self.assertRaises(PermissionError):
            await self.do('assign', guild=123)
        for obj, attr, value in [(self.starter,'webhook_id',44), (self.thread,'parent_id',33),
                                 (self.member,'bot',True), (self.starter,'content','Fake')]:
            previous = getattr(obj, attr)
            setattr(obj,attr,value)
            with self.assertRaises(PermissionError):
                await self.do('assign')
            setattr(obj,attr,previous)

    async def test_handoff(self):
        await self.do('assign')
        await self.do('pause',10)
        await self.do('assign')
        self.assertEqual(self.s.ticket(8)['state'],'paused')
        await self.do('resume',10)
        self.assertEqual(self.s.ticket(8)['actor'],10)
        await self.do('cancel')
        await self.pilot.run()
        self.model.assert_not_called()

    async def test_duplicate(self):
        await asyncio.gather(self.do('assign'),self.do('assign',10))
        await self.pilot.run()
        self.github.comment.assert_not_called()
        for _ in range(2):
            await self.pilot.run(approved_report='Reviewed answer')
        self.github.comment.assert_awaited_once()
        self.thread.send.assert_awaited_once()
        self.model.assert_awaited_once()

    async def test_revoked(self):
        await self.do('assign')
        await self.pilot.run()
        self.member.roles=[]
        with self.assertRaises(PermissionError):
            await self.pilot.run(approved_report='Reviewed answer')
        self.assertEqual(self.s.ticket(8)['state'],'paused')
        self.github.comment.assert_not_called()

    async def test_stop(self):
        await self.do('assign')
        self.scope.stop_file.touch()
        with self.assertRaises(PermissionError):
            await self.pilot.run()
        self.model.assert_not_called()

    async def test_partial(self):
        await self.do('assign')
        await self.pilot.run()
        self.thread.send.side_effect=TimeoutError
        with self.assertRaises(TimeoutError):
            await self.pilot.run(approved_report='Reviewed answer')
        service=Support(self.client,self.scope,self.path/'jobs')
        self.addCleanup(service.db.close)
        self.assertEqual(service.ticket(8)['pending'],'reply')
        await Pilot(service,8,self.github,self.model).run(approved_report='Reviewed answer')
        self.github.comment.assert_awaited_once()
        self.thread.send.assert_awaited_once()


class AdapterTest(unittest.IsolatedAsyncioTestCase):
    async def test_no_credential_access_on_invalid_target(self):
        from hermes_support.github import GitHub
        provider = AsyncMock()
        github = GitHub(8, provider)
        with self.assertRaises(PermissionError):
            await github.read_public_issue(9)
        for text in ['@someone', 'https://example.org', '<img>', '![image](x)']:
            with self.assertRaises(ValueError):
                await github.comment(8, text)
        provider.assert_not_called()

    async def test_transferred_closed_or_pr(self):
        from hermes_support.github import GitHub
        github = GitHub(8, AsyncMock())
        for fields in [{'state':'closed'}, {'url':'another repository'}, {'pull_request':{}}]:
            github.request = AsyncMock(return_value=dict({'url':github.url, 'state':'open'}, **fields))
            with self.assertRaises(PermissionError):
                await github.read_public_issue(8)
