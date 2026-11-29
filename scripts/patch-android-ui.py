from pathlib import Path
import re

PROJECT = Path("extracted/munqidh-android")
HTML = PROJECT / "app/src/main/assets/index.html"

page = HTML.read_text(encoding="utf-8")

css_marker = "  /* Munqidh home spacing and dark-mode readability refinement v1.8 */"
if css_marker not in page:
    css = """
  /* Munqidh home spacing and dark-mode readability refinement v1.8 */
  .screens{min-height:0}
  .screen{padding:26px 20px 38px;scroll-padding-top:20px}
  #screen-home{padding-top:28px;padding-bottom:40px}
  #screen-home .home-hero{margin:4px 0 22px}
  #screen-home .behavior-card{margin:0 0 22px;padding:18px}
  #screen-home .behavior-stats{gap:12px;margin-top:16px}
  #screen-home .behavior-stat{min-height:68px;padding:12px}
  #screen-home .behavior-message{margin-top:14px}
  #screen-home .behavior-actions{gap:10px;margin-top:15px}
  #screen-home .behavior-footnote{margin-top:12px}
  #screen-home .resume{margin:0 0 18px;padding:16px 18px;min-height:68px}
  #screen-home .role-card{padding:18px;min-height:86px;gap:15px}
  #screen-home .role-card + .role-card{margin-top:15px}
  #screen-home > .footnote{margin:20px 2px 6px;line-height:1.55}
  @media (prefers-color-scheme: dark){
    :root{
      --ink-soft:rgba(230,244,241,.76);
      --hairline:rgba(230,244,241,.18);
    }
    .home-hero p,
    .role-card p,
    .behavior-intro,
    .behavior-message,
    .behavior-footnote,
    .footnote,
    .wordmark span,
    .section-label,
    .field .hint{
      color:rgba(230,244,241,.76);
    }
    #screen-home .behavior-card{
      background:#17393A;
      border-color:rgba(230,244,241,.18);
    }
    #screen-home .behavior-stat{
      background:#10292A;
      border-color:rgba(230,244,241,.16);
    }
  }
"""
    if page.count("</style>") != 1:
        raise SystemExit("Could not find the unique closing style tag")
    page = page.replace("</style>", css + "\n</style>", 1)

# Reassert the home screen scroll position after activation so restored WebView
# scroll state cannot leave the top of a card underneath the app header.
old_show = '''    $("screen-"+name).classList.add("active");
    $("screen-"+name).scrollTop = 0;'''
new_show = '''    var targetScreen = $("screen-"+name);
    targetScreen.classList.add("active");
    targetScreen.scrollTop = 0;
    // Android WebView can restore a prior scroll offset after screen activation.
    requestAnimationFrame(function(){ targetScreen.scrollTop = 0; });'''
if old_show in page:
    page = page.replace(old_show, new_show, 1)
elif "Android WebView can restore a prior scroll offset" not in page:
    raise SystemExit("Could not locate the show() screen-activation block")

HTML.write_text(page, encoding="utf-8")
print("Applied Munqidh v1.8 spacing, dark-mode contrast and screen scroll reset.")
