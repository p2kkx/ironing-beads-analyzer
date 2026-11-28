"""Renders IRB-FORMAT.md to a standalone HTML page (used by the GitHub Pages workflow)."""
import sys
import markdown

src, dst = sys.argv[1:3]
body = markdown.markdown(open(src, encoding="utf-8").read(), extensions=["tables", "fenced_code"])
open(dst, "w", encoding="utf-8").write(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>IRB format – Ironing Bead Analyzer</title>
<style>
  :root {{ --bg:#fafafa; --fg:#1b1b1f; --muted:#666; --card:#fff; --line:#ddd; --accent:#2b6cb0; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#17181b; --fg:#e8e8ec; --muted:#9a9aa3; --card:#212227; --line:#3a3b42; --accent:#6aa5e8; }}
  }}
  body {{ margin:0; background:var(--bg); color:var(--fg); font:16px/1.6 system-ui, sans-serif; }}
  main {{ max-width:820px; margin:0 auto; padding:24px 16px 64px; }}
  a {{ color:var(--accent); }}
  code {{ font-size:.9em; background:var(--card); border:1px solid var(--line); border-radius:4px; padding:0 4px; }}
  pre {{ overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:6px; padding:12px; }}
  pre code {{ border:0; padding:0; background:none; }}
  table {{ border-collapse:collapse; display:block; overflow-x:auto; }}
  th, td {{ border:1px solid var(--line); padding:4px 10px; text-align:left; vertical-align:top; }}
</style>
</head>
<body>
<main>
<p><a href="./">&larr; Ironing Bead Analyzer</a></p>
{body}
</main>
</body>
</html>
""")
