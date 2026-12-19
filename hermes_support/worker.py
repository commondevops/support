"""Single pilot consumer. Supply isolated investigator and scoped GitHub adapter."""
import asyncio
import discord


class Pilot:
    def __init__(self, support, issue, github, investigate):
        self.support, self.issue = support, issue
        self.github, self.investigate = github, investigate
        self.lock = asyncio.Lock()

    async def check(self, revision):
        service, number = self.support, self.issue
        row = service.ticket(number)
        if not row or row['state'] != 'active' or row['revision'] != revision:
            raise PermissionError
        try:
            linked, thread = await service.verify(row['thread'], row['actor'])
            if linked != number or not await self.github.is_open(number):
                raise PermissionError
        except Exception:
            with service.db:
                service.db.execute("""UPDATE tickets SET state='paused',revision=revision+1
                    WHERE issue=? AND revision=? AND state='active'""", (number, revision))
            raise
        if service.ticket(number)['revision'] != revision or service.scope.stop_file.exists():
            raise PermissionError
        return thread

    async def run(self, *, approved_report=None):
        """First call stages a private draft. Pilot release requires exact reviewed text."""
        async with self.lock:
            service, number = self.support, self.issue
            row = service.ticket(number)
            if not row or row['state'] != 'active' or row['pending']:
                return 'inactive or requires reconciliation'
            rev = row['revision']
            await self.check(rev)
            report = row['report']
            if not report:
                evidence = await self.github.read_public_issue(number)
                await self.check(rev)
                report = await self.investigate(evidence)
                if not isinstance(report, str) or not report.strip() or len(report) > 1500:
                    raise ValueError('Invalid draft')
                await self.check(rev)
                with service.db:
                    service.db.execute('UPDATE tickets SET report=? WHERE issue=? AND revision=?',
                                       (report, number, rev))
                return 'awaiting private review'
            if approved_report != report:
                return 'awaiting private review'
            comment = row['comment']
            for target in ('comment', 'reply'):
                if row[target]:
                    continue
                thread = await self.check(rev)
                with service.db:
                    changed = service.db.execute("""UPDATE tickets SET pending=?
                        WHERE issue=? AND revision=? AND state='active' AND pending IS NULL
                        AND comment IS ? AND reply IS NULL""", (target, number, rev, comment))
                    if changed.rowcount != 1:
                        return 'recheck state'
                # Uncertain results keep the reservation until reconciled manually.
                if target == 'comment':
                    comment = result = int(await self.github.comment(number, report))
                else:
                    link = f'https://github.com/commondevops/support/issues/{number}#issuecomment-{comment}'
                    message = await thread.send(f'Hermes reviewed #{number}. See the assessment and next step on GitHub. <{link}>',
                                                allowed_mentions=discord.AllowedMentions.none())
                    result = message.id
                with service.db:
                    service.db.execute(f'UPDATE tickets SET {target}=?, pending=NULL WHERE issue=?',
                                       (result, number))
            with service.db:
                service.db.execute("UPDATE tickets SET state='completed' WHERE issue=? AND revision=? AND state='active'",
                                   (number, rev))
            return 'delivered'
