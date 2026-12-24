# Being found in search

- Ask first what somebody would type, and what they want then: to learn, to compare, to buy, to find this very place. Look at what the results page already shows for it. If the page does not answer that better than those, no tag will help.
- One page per purpose. Two pages for the same search weaken each other: join them and redirect the old one.
- Check that it can be found at all before anything else: the page answers 200, is not blocked in robots.txt, has no `noindex`, names itself as canonical, is linked from another page, and has its words in the HTML and not only after scripts have run.
- Title: what the page is, in words people use, about 50 to 60 characters, different on each page. Description: a true sentence that makes somebody choose it; it does not affect the ranking. One clear `h1`.
- Answer the question in the first paragraph, then go deeper. Show what only this owner has: own photographs, prices, measurements, experience, and who wrote it. That is also what AI answers quote.
- Local business: a complete Google Business Profile with the right category, hours and photographs, the same name, address and phone number everywhere, and honest reviews. For a shop or a cafe this matters more than the website.
- Structured data (JSON-LD) only for what is visible on the page. It can bring a richer result, never a higher place by itself.
- Speed people notice: largest part shown within 2.5 s, response to a press within 0.2 s, almost nothing jumping (0.1 or less), for three visits out of four.
- Never suggest bought links, hidden words, invented reviews, or hundreds of near-equal pages. They get sites removed.
- Say what is known and what is a guess. Nobody can promise first place. New pages take weeks to months.
- Put advice in order: what stops the page being found, then what it says, then the rest. Three things to do this week are better than thirty.

## In a project
- Real `<a href>` links; addresses in plain words; redirects 301 and in one step; a 404 that answers 404.
- Server-rendered or static HTML for anything that should be found. `sitemap.xml` with only canonical pages that answer 200, and true `lastmod` dates.
- `<html lang>`; `hreflang` in both directions if there are several languages.
- Images: real `alt`, width and height, modern format, lazy below the first screen but never the main image.
- Open Graph title, description and a 1200x630 picture.
- JSON-LD that passes the schema validator and matches the page: Organization or LocalBusiness, Product, Article, BreadcrumbList as they apply.
- Check with `curl` that title, canonical, heading and text are in the raw HTML. Run Lighthouse on a phone setting, before and after.
