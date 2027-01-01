# Shop style

Colours are CSS variables at the top of `static/css/site.css`. Never put colour codes in templates.

- Forest green `--forest` #123C2B for the header and dark bands, green `--primary` #1B5E3F for buttons, white `--page` #FFFFFF, charcoal `--text` #22292B
- The page background is `static/img/contours.svg` over a pale green fade. The home banner is `static/img/hero.jpg`, and its photo credit must stay.
- Headings use Barlow Condensed in capitals. Body text uses Barlow at 17px. Both are in `static/fonts/`.
- Marigold `--accent` #F5B301 is for the main banner button, tags and highlights, always with dark text on it.
- Prayer flags (`static/img/flags.svg`) hang above the footer only.
- Design at 360-412px first with one column and a menu button.
- Use two columns at 768px. Use three columns at 1024px. The full menu shows at 1280px.
- Keep tap targets at least 44px, focus rings visible and body text contrast at least 4.5 to 1.
- Don't rely on colour alone, hide actions behind hover or force sideways scrolling.
- Customer account pages use `static/css/account.css`: a charcoal menu on the left, a white page and pale grey cards. The menu folds up below 1024px.
- The admin has its own look in `static/css/admin.css`, white with a forest green menu and green accents. Dark is a choice at the top of the page. Its colours are at the top of the file.
- TODO - dark theme for the shop
