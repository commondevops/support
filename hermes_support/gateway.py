"""Support command group for the existing Discord client. No message listener."""
import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import discord
from discord import app_commands

COMMANDS = ('assign', 'status', 'pause', 'resume', 'cancel', 'summarize')
START = re.compile(r'Common DevOps support request #(\d+)\n<https://github.com/commondevops/support/issues/\1>')


@dataclass(frozen=True)
class Scope:
    guild: int
    forum: int
    admin: int
    webhook: int  # public webhook ID only
    stop_file: Path

    def __post_init__(self):
        ids = (self.guild, self.forum, self.admin, self.webhook)
        if len(set(ids)) != 4 or any(type(x) is not int or x <= 0 for x in ids):
            raise ValueError('Four distinct positive IDs required')


class Support:
    def __init__(self, client, scope, path):
        self.client, self.scope = client, scope
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS tickets(
              issue INTEGER PRIMARY KEY, thread INTEGER UNIQUE, actor INTEGER,
              state TEXT, revision INTEGER, report TEXT, comment INTEGER,
              reply INTEGER, pending TEXT);
            CREATE TABLE IF NOT EXISTS events(
              interaction INTEGER PRIMARY KEY, issue INTEGER, actor INTEGER,
              action TEXT, state TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

    def ticket(self, issue):
        return self.db.execute('SELECT * FROM tickets WHERE issue=?', (issue,)).fetchone()

    async def verify(self, thread_id, actor):
        cfg = self.scope
        if cfg.stop_file.exists():
            raise PermissionError
        guild = self.client.get_guild(cfg.guild)
        if not guild:
            raise PermissionError
        member = await guild.fetch_member(actor)
        if member.bot or cfg.admin not in {role.id for role in member.roles}:
            raise PermissionError
        thread = await guild.fetch_channel(thread_id)
        if (thread.type != discord.ChannelType.public_thread or thread.guild.id != cfg.guild
                or thread.parent_id != cfg.forum or thread.archived or thread.locked):
            raise PermissionError
        starter = await thread.fetch_message(thread_id)
        match = START.fullmatch(starter.content)
        if starter.webhook_id != cfg.webhook or not match or cfg.stop_file.exists():
            raise PermissionError
        return int(match[1]), thread

    async def control(self, interaction, action):
        if (action not in COMMANDS or interaction.guild_id != self.scope.guild
                or interaction.type != discord.InteractionType.application_command
                or interaction.user.bot):
            raise PermissionError
        actor, thread = interaction.user.id, interaction.channel_id
        issue, _ = await self.verify(thread, actor)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.ticket(issue)
            if row and row['thread'] != thread:
                raise PermissionError
            state = row['state'] if row else 'unassigned'
            if self.db.execute('SELECT 1 FROM events WHERE interaction=?', (interaction.id,)).fetchone():
                return state
            if action == 'assign' and not row:
                state = 'active'
                self.db.execute('INSERT INTO tickets(issue,thread,actor,state,revision) VALUES(?,?,?,?,1)',
                                (issue, thread, actor, state))
            elif row and (state, action) in {
                    ('active','pause'), ('paused','resume'), ('active','cancel'), ('paused','cancel')}:
                state = {'pause':'paused', 'resume':'active', 'cancel':'cancelled'}[action]
                self.db.execute('UPDATE tickets SET state=?, actor=?, revision=revision+1 WHERE issue=?',
                                (state, actor, issue))
            self.db.execute('INSERT INTO events(interaction,issue,actor,action,state) VALUES(?,?,?,?,?)',
                            (interaction.id, issue, actor, action, state))
            if action == 'summarize' and state == 'active' and row['report']:
                return row['report'][:1500]
            return f'Issue #{issue} · {state}' + (' · check delivery' if row and row['pending'] else '')

    def group(self):
        group = app_commands.Group(name='hermes', description='Manage this support ticket', guild_only=True)
        def make_callback(action):
            async def handle(interaction: discord.Interaction):
                await interaction.response.defer(ephemeral=True, thinking=True)
                try:
                    result = await self.control(interaction, action)
                except Exception as error:
                    logging.warning('Support denied actor=%s thread=%s action=%s reason=%s',
                                    interaction.user.id, interaction.channel_id, action, type(error).__name__)
                    result = 'Unavailable or unauthorized for this ticket.'
                await interaction.followup.send(result, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
            return handle
        for action in COMMANDS:
            group.command(name=action, description=f'{action.capitalize()} this support task')(make_callback(action))
        return group
