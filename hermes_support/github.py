"""Fixed-repository REST adapter for the pilot. Keep this process outside the model."""
import re
import aiohttp


class GitHub:
    def __init__(self, number, token_provider):
        if type(number) is not int or number <= 0:
            raise ValueError('Expected pilot issue number')
        self.number = number
        self.token_provider = token_provider
        self.url = f'https://api.github.com/repos/commondevops/support/issues/{number}'

    async def request(self, number, report=None):
        if number != self.number:
            raise PermissionError
        token = await self.token_provider()
        if not token:
            raise PermissionError
        headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json'}
        async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.request('GET' if report is None else 'POST',
                                       self.url if report is None else self.url + '/comments',
                                       json=None if report is None else {'body':report},
                                       allow_redirects=False) as response:
                if response.status != (200 if report is None else 201):
                    raise RuntimeError(f'GitHub HTTP {response.status}')
                return await response.json()

    async def read_public_issue(self, number):
        item = await self.request(number)
        if item['url'] != self.url or 'pull_request' in item or item['state'] != 'open':
            raise PermissionError
        return {'title':item['title'][:256], 'body':(item['body'] or '')[:8000]}

    async def is_open(self, number):
        await self.read_public_issue(number)
        return True

    async def comment(self, number, report):
        if not report.strip() or len(report) > 1500 or re.search(r'@|<|!\[|https?://', report, re.I):
            raise ValueError('Provide a plain assessment without mentions or embedded links')
        return (await self.request(number, '### Hermes support assessment\n\n' + report))['id']
