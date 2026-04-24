import sys
import agent


def parse_entries(lines):
    """
    Parse lines in either format:
      https://example.com/article
      https://youtu.be/xyz | John Smith

    Returns list of {"url": ..., "author": ...} dicts.
    Author is None when not provided.
    """
    entries = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            url, author = line.split("|", 1)
            entries.append({"url": url.strip(), "author": author.strip()})
        else:
            entries.append({"url": line, "author": None})
    return entries


def get_entries():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            lines = f.readlines()
        entries = parse_entries(lines)
        print(f"Loaded {len(entries)} URL(s) from {sys.argv[1]}")
        for e in entries:
            author_tag = f"  (author: {e['author']})" if e["author"] else ""
            print(f"  {e['url']}{author_tag}")
        print()
        return entries

    print("=" * 60)
    print("  Announce Blogs V2 — AI Blog Reader")
    print("=" * 60)
    print("Paste URLs (one per line). For YouTube add author after |")
    print("  e.g.  https://youtu.be/abc | John Smith")
    print("Blank line to start.\n")

    lines = []
    while True:
        line = input().strip()
        if not line:
            break
        lines.append(line)
    return parse_entries(lines)


def main():
    entries = get_entries()
    if not entries:
        print("No URLs provided. Exiting.")
        return

    result = agent.run(entries)
    print(f"\n[done] {result}")


if __name__ == "__main__":
    main()
