"""Research command — deep research: search → fetch → follow links → save → synthesize."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from urllib.parse import urlparse

import typer
from rich.markup import escape

from hyperresearch.cli._output import console, err_console, output
from hyperresearch.core.fetcher import (
    discard_unindexed_note,
    existing_live_note_for_url,
    reclaim_orphaned_source_row,
)
from hyperresearch.models.output import error, success


def research(
    topic: str = typer.Argument(..., help="Research topic or question"),
    max_results: int = typer.Option(5, "--max", "-m", help="Max search results to fetch"),
    depth: int = typer.Option(0, "--depth", "-d", help="Link-follow depth (0 = no following)"),
    max_pages: int = typer.Option(10, "--max-pages", help="Max total pages to fetch"),
    tags: list[str] = typer.Option([], "--tag", "-t", help="Tags for all created notes"),
    parent: str | None = typer.Option(None, "--parent", "-p", help="Parent topic"),
    provider_name: str | None = typer.Option(None, "--provider", help="Web provider override"),
    objective: str | None = typer.Option(
        None,
        "--objective",
        help=(
            "Keenable provider only: two or three sentences of public task context the topic "
            "leaves out (at most 1,000 characters; no personal or confidential details). "
            "Ignored by other providers."
        ),
    ),
    json_output: bool = typer.Option(False, "--json", "-j", help="JSON output"),
) -> None:
    """Deep research: search the web, fetch results, save as linked notes, generate synthesis."""
    from hyperresearch.core.note import indexed_note_ids, write_note
    from hyperresearch.core.sync import compute_sync_plan, execute_sync
    from hyperresearch.core.vault import Vault, VaultError
    from hyperresearch.models.note import slugify
    from hyperresearch.web.base import get_provider
    from hyperresearch.web.keenable_provider import KeenableProvider

    try:
        vault = Vault.discover()
    except VaultError as e:
        if json_output:
            output(error(str(e), "NO_VAULT"), json_mode=True)
        else:
            console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1)

    vault.auto_sync()
    conn = vault.db
    prov = get_provider(
        provider_name or vault.config.web_provider,
        profile=vault.config.web_profile,
        magic=vault.config.web_magic,
        settings=vault.config.fetch,
        gates=vault.config.junk,
    )

    # Step 1: Search
    if not json_output:
        console.print(f"[bold]Researching:[/] {topic}")
        console.print(f"[dim]Provider: {prov.name}, max results: {max_results}, depth: {depth}[/]")

    try:
        if objective and isinstance(prov, KeenableProvider):
            search_results = prov.search(topic, max_results=max_results, objective=objective)
        else:
            search_results = prov.search(topic, max_results=max_results)
    except NotImplementedError:
        hint = (
            "Use your agent's search, then run 'hyperresearch fetch URL' for each URL.\n"
            "Or choose a search provider from the README for this run only and retry with\n"
            "'hyperresearch research \"TOPIC\" --provider NAME'.\n"
            "See https://github.com/jordan-gibbs/hyperresearch#web-providers"
        )
        if json_output:
            message = f"Provider '{prov.name}' does not support web search. {hint}"
            output(error(message, "NO_SEARCH"), json_mode=True)
        else:
            console.print(f"[red]Provider '{prov.name}' cannot search.[/]\n{hint}")
        raise typer.Exit(1)

    if not search_results:
        if json_output:
            output(success({"notes_created": [], "topic": topic}, vault=str(vault.root)), json_mode=True)
        else:
            console.print("[yellow]No results found.[/]")
        return

    if not json_output:
        console.print(f"[green]Found {len(search_results)} results[/]")

    # Step 2: Fetch and save each result
    created_notes: list[dict] = []
    fetched_urls: set[str] = set()
    pages_fetched = 0

    for result in search_results:
        if pages_fetched >= max_pages:
            break
        note_data = _save_result(vault, conn, prov, result, tags, parent)
        if note_data:
            created_notes.append(note_data)
            fetched_urls.add(result.url)
            pages_fetched += 1
            if not json_output:
                console.print(f"  [green]+[/] {note_data['title']}")

    # Step 3: Follow links (depth > 0)
    if depth > 0 and pages_fetched < max_pages:
        links_to_follow = _extract_links_from_results(search_results)
        for d in range(depth):
            if pages_fetched >= max_pages:
                break
            next_links: list[str] = []
            for link_url in links_to_follow:
                if pages_fetched >= max_pages:
                    break
                if link_url in fetched_urls:
                    continue
                # Check if already in DB (an orphaned row — note deleted — is not a duplicate)
                if existing_live_note_for_url(conn, link_url):
                    fetched_urls.add(link_url)
                    continue

                try:
                    result = prov.fetch(link_url)
                    note_data = _save_result(vault, conn, prov, result, tags, parent)
                    if note_data:
                        created_notes.append(note_data)
                        fetched_urls.add(link_url)
                        pages_fetched += 1
                        if not json_output:
                            console.print(f"  [dim]+[/] {note_data['title']} [dim](depth {d + 1})[/]")
                        # Collect links from this page for next depth
                        next_links.extend(_extract_links_from_results([result]))
                except Exception:
                    continue
            links_to_follow = [u for u in next_links if u not in fetched_urls]

    # Step 4: Sync to index everything
    plan = compute_sync_plan(vault)
    if plan.to_add or plan.to_update:
        execute_sync(vault, plan)

    # Step 5: Generate synthesis note (map-of-content)
    if created_notes:
        moc_id = slugify(f"research-{topic}")
        wiki_links = "\n".join(
            f"- [[{n['note_id']}]] — {n.get('summary', n['title'])}"
            for n in created_notes
        )
        moc_body = (
            f"# Research: {topic}\n\n"
            f"**{len(created_notes)} sources collected** "
            f"on {datetime.now(UTC).strftime('%Y-%m-%d')}.\n\n"
            f"## Sources\n\n{wiki_links}\n"
        )

        moc_tags = list(set([*tags, "research", "moc"]))
        moc_path = write_note(
            vault.notes_dir,
            title=f"Research: {topic}",
            body=moc_body,
            note_id=moc_id,
            tags=moc_tags,
            status="review",
            note_type="moc",
            parent=parent,
            summary=f"Research synthesis: {topic} ({len(created_notes)} sources)",
            taken_ids=indexed_note_ids(conn),
        )
        # The id write_note chose: a second run on the same topic gets "-2".
        moc_id = moc_path.stem

        # Final sync to pick up the MOC
        plan = compute_sync_plan(vault)
        if plan.to_add or plan.to_update:
            execute_sync(vault, plan)

        created_notes.append({
            "note_id": moc_id,
            "title": f"Research: {topic}",
            "type": "moc",
            "path": str(moc_path.relative_to(vault.root)),
        })

        if not json_output:
            console.print(f"\n[bold green]Synthesis:[/] [[{moc_id}]]")

    # Step 6: Holistic auto-linking across all new notes
    if created_notes:
        from hyperresearch.core.linker import auto_link

        note_ids = [n["note_id"] for n in created_notes]
        link_report = auto_link(vault, note_ids)
        if link_report:
            plan = compute_sync_plan(vault)
            if plan.to_add or plan.to_update:
                execute_sync(vault, plan)
            if not json_output:
                total_links = sum(len(v) for v in link_report.values())
                console.print(f"[green]Auto-linked:[/] {total_links} connections across {len(link_report)} notes")

    # Step 7: Surface hub notes
    hubs = []
    if created_notes:
        hub_rows = conn.execute(
            "SELECT target_id, COUNT(*) as cnt FROM links "
            "WHERE target_id IS NOT NULL GROUP BY target_id ORDER BY cnt DESC LIMIT 5"
        ).fetchall()
        for row in hub_rows:
            title_row = conn.execute("SELECT title FROM notes WHERE id = ?", (row["target_id"],)).fetchone()
            if title_row:
                hubs.append({"id": row["target_id"], "title": title_row["title"], "inbound_links": row["cnt"]})
        if hubs and not json_output:
            console.print("\n[bold]Hub notes[/] (most connected):")
            for h in hubs:
                console.print(f"  [{h['inbound_links']} links] [[{h['id']}]] {h['title']}")

    # Output
    data = {
        "topic": topic,
        "provider": prov.name,
        "notes_created": created_notes,
        "total_fetched": pages_fetched,
        "depth": depth,
        "hubs": hubs,
    }

    if json_output:
        output(success(data, count=len(created_notes), vault=str(vault.root)), json_mode=True)
    elif not created_notes:
        console.print(
            "[yellow]No notes created:[/] every result was skipped "
            "(no content, already in the vault, or a login wall)."
        )
    else:
        console.print(
            f"\n[bold]Done:[/] {len(created_notes)} notes created. "
            f"Start with: hyperresearch note show {created_notes[-1]['note_id']} -j"
        )


def _save_result(vault, conn, prov, result, tags, parent) -> dict | None:
    """Save a single WebResult as a note. Returns note data dict or None if skipped."""
    from hyperresearch.core.note import indexed_note_ids, write_note

    if not result.content.strip():
        return None

    url = result.url

    # Skip login redirects
    if result.looks_like_login_wall(url, vault.config.junk):
        return None

    # Skip if already fetched (an orphaned row — note deleted — is not a duplicate)
    if existing_live_note_for_url(conn, url):
        return None

    title = result.title or urlparse(url).path.split("/")[-1] or "Untitled"
    domain = result.domain
    content_hash = hashlib.sha256(result.content.encode("utf-8")).hexdigest()[:16]

    extra_meta = {
        "source": url,
        "source_domain": domain,
        "fetched_at": result.fetched_at.isoformat(),
        "fetch_provider": prov.name,
    }

    note_path = write_note(
        vault.notes_dir,
        title=title,
        body=result.content,
        tags=tags,
        status="draft",
        source=url,
        parent=parent,
        extra_frontmatter=extra_meta,
        taken_ids=indexed_note_ids(conn),
    )

    # Auto-enrich: add suggested tags and summary before sync
    from hyperresearch.core.enrich import enrich_note_file

    enrich_note_file(note_path, conn, tags)

    # Sync so the note exists in the notes table (needed for FK on sources)
    from hyperresearch.core.sync import compute_sync_plan, execute_sync

    note_id = note_path.stem
    plan = compute_sync_plan(vault)
    if plan.to_add or plan.to_update:
        execute_sync(vault, plan)

    # A note sync did not index under its own id is skipped: its source row
    # would point at whichever file holds that id.
    refused = discard_unindexed_note(vault, note_path)
    if refused:
        err_console.print(f"[yellow]Skipped:[/] {escape(refused)}")
        return None

    conn.execute(
        """INSERT OR IGNORE INTO sources (url, note_id, domain, fetched_at, provider, content_hash)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (url, note_id, domain, result.fetched_at.isoformat(), prov.name, content_hash),
    )
    # The INSERT is also a no-op on an orphaned row (note deleted); claim it
    reclaim_orphaned_source_row(
        conn, url, note_id, domain, result.fetched_at.isoformat(), prov.name, content_hash
    )
    conn.commit()

    return {
        "note_id": note_id,
        "title": title,
        "url": url,
        "domain": domain,
        "path": str(note_path.relative_to(vault.root)),
        "word_count": len(result.content.split()),
        "summary": result.content[:120].replace("\n", " ").strip(),
    }


def _extract_links_from_results(results) -> list[str]:
    """Extract outbound HTTP links from result content."""
    urls = []
    url_re = re.compile(r'https?://[^\s<>\[\]"\']+')
    for r in results:
        for match in url_re.finditer(r.content):
            url = match.group(0).rstrip(".,;:)")
            # Skip common noise
            parsed = urlparse(url)
            if parsed.netloc and not any(
                skip in parsed.netloc
                for skip in ["google.com", "facebook.com", "twitter.com", "youtube.com"]
            ):
                urls.append(url)
    return list(dict.fromkeys(urls))  # Dedupe, preserve order
