import asyncio
import os
from domains import public_host
import re
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")
PRIORITY = ("leadership", "team", "about", "company", "contact", "pricing", "customers")


def site_hosts(domain):
    root = domain.removeprefix("www.")
    return {root, "www." + root}


def parse(html, url, domain):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("script,style,svg,noscript,iframe,template"):
        tag.decompose()
    links, profiles, emails = {}, {}, set()
    for a in soup.select("a[href]"):
        href = a["href"]
        if href.startswith("mailto:"):
            emails.update(EMAIL.findall(href.split("?")[0]))
            continue
        try:
            target = urlsplit(urljoin(url, href))
        except ValueError:
            continue
        host = target.hostname or ""
        path = target.path.rstrip("/")
        if host in ("linkedin.com", "www.linkedin.com") and path.startswith("/in/"):
            profiles["https://www.linkedin.com" + path] = a.get_text(" ", strip=True)[:80]
        if host in site_hosts(domain) and target.scheme == "https" and path:
            for i, key in enumerate(PRIORITY):
                if key in path.lower() and not re.search(r"^/(?:blog|docs|customers|solutions)/|/careers", path):
                    links[f"https://{host}{path}/" if target.path.endswith("/") else f"https://{host}{path}"] = (i, len(path))
                    break
    for tag in soup.select("pre,code"):
        tag.decompose()
    root = domain.removeprefix("www.")
    for email in EMAIL.findall(soup.get_text(" ", strip=True)):
        local, host = email.lower().split("@")
        if (host == root or host.endswith("." + root)) and re.fullmatch(r"[a-z]+(?:[-_][a-z]+)*", local):
            emails.add(email)
    emails = {email for email in emails if email.lower().split("@")[1]
              not in {"example.com", "example.net", "example.org"}}
    for tag in soup.select("nav,footer,header nav,[role=navigation],[role=dialog]"):
        tag.decompose()
    lines = [" ".join(t.split()) for t in soup.stripped_strings]
    return links, profiles, emails, list(dict.fromkeys(lines))


async def crawl(state):
    domain = state["domain"]
    pending = {f"https://{domain}": (-1, 0)}
    seen, sources, errors, profiles, emails, texts = set(), [], [], {}, set(), []
    leadership_text = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
        page = await browser.new_page(service_workers="block")
        allowed = {}
        page.set_default_timeout(13000)

        async def restrict(route):
            req = route.request
            target = urlsplit(req.url)
            host = target.hostname
            if not host or target.scheme != "https" or target.port not in (None, 443):
                return await route.abort()
            if req.resource_type in ("image", "media", "font") or (
                req.is_navigation_request() and host not in site_hosts(domain)
            ):
                await route.abort()
            else:
                if host not in allowed:
                    allowed[host] = await public_host(host)
                if not allowed[host]:
                    return await route.abort()
                await route.continue_()

        await page.context.route("**/*", restrict)
        for _ in range(6):
            if not pending:
                break
            url = min(pending, key=pending.get)
            del pending[url]
            seen.add(url.rstrip("/"))
            try:
                response = await page.goto(url, wait_until="domcontentloaded")
                if urlsplit(page.url).hostname not in site_hosts(domain):
                    errors.append(f"{url} redirected outside company site")
                    continue
                if not response or not response.ok:
                    errors.append(f"{url} HTTP {response.status if response else 'unavailable'}")
                    continue
                await asyncio.sleep(1.2)
                if re.search("just a moment|access denied|verify you are human", await page.title(), re.I):
                    errors.append(f"{url} blocked")
                    continue
                links, people, contacts, lines = parse(await page.content(), page.url, domain)
                seen.add(page.url.rstrip("/"))
                for link, rank in links.items():
                    if link.rstrip("/") not in seen:
                        pending[link] = rank
                profiles.update(people)
                emails.update(contacts)
                if not lines:
                    errors.append(f"{url} empty")
                    continue
                sources.append(page.url)
                if re.search(r"/(company|team|leadership|about)(/|-|$)", urlsplit(page.url).path):
                    leadership_text.extend(lines)
                important = [i for i, line in enumerate(lines) if re.search(
                    r"founder|\bCEO\b|\bCTO\b|chief executive|leadership", line, re.I)]
                excerpts = [" ".join(lines[max(i-2,0):i+3]) for i in important[:10]]
                texts.append(page.url + "\n" + "\n".join(excerpts + lines)[:2400])
            except Exception as exc:
                errors.append(f"{url} {type(exc).__name__}")
        await browser.close()
    return dict(sources=sources, errors=errors, profiles=profiles, emails=sorted(emails),
                leadership_text=" ".join(leadership_text), content="\n".join(texts))





