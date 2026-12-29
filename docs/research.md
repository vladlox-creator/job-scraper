# What other scrapers taught this one

Before the second version I read the relevant source code of 19 open-source projects. These are the notes: what works, why, and what this scraper does with it. No code was copied.

I chose projects that collect job listings, or that are widely used and still maintained. I left out tools whose main purpose is getting past bot protection.

## Ideas used here

| Idea | Seen in | Why it works | Here |
|---|---|---|---|
| Read skills from the whole description, not only from tags | [freehire](https://github.com/strelov1/freehire), [jobseek](https://github.com/colophon-group/jobseek), [jobtrawl](https://github.com/agentfirsthq/jobtrawl) | Tags are missing or too general | Jobs that name a skill went from 106 to 210 of 243 in the first test |
| Treat names that are also words with care: Go, React, Spark, Swift | freehire, jobtrawl | "Go to market" is not a programming language | Capital letters and neighbours decide |
| Prefer a missing salary to a wrong one | jobseek, jobtrawl | A wrong number is worse than an empty cell | Only yearly ranges with a currency. Bonuses, sales targets and monthly pay are skipped |
| Salaries on Remote OK are yearly US dollars | freehire, [ats-scrapers](https://github.com/kalil0321/ats-scrapers) | The API does not say it | The currency is filled in |
| Some descriptions are encoded twice | freehire | A simple reader sees `&lt;p&gt;` instead of text | Decoded first. It was 115 of 600 listings on Arbeitnow |
| Remember when a job was first and last seen | jobtrawl | A job that is missing today is not always closed | `first_seen` and `last_seen` columns |
| One bad item must not stop the rest | [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Sites always have a few odd entries | A broken listing is skipped and counted |
| Watch the results, not only the errors | [Spidermon](https://github.com/scrapinghub/spidermon) | A changed site often gives empty data without an error | Warnings for far fewer listings than usual, and for empty companies or locations |
| Obey robots.txt with a complete parser | [Scrapy](https://github.com/scrapy/scrapy) | Python's own parser ignores `*` in rules, and got a Jobicy rule wrong | Scrapy's `protego` |
| Repeat after 408, 429 and 5xx, follow Retry-After | Scrapy, [Crawlee](https://github.com/apify/crawlee-python) | Most failures pass in seconds | 3 more tries, at most 60 seconds of waiting each |
| Test each site on a saved page with the expected result | [recipe-scrapers](https://github.com/hhursev/recipe-scrapers) | Tests are quick and do not depend on the site | `tests/samples/` |

## Ideas not used, and why

| Idea | Seen in | Why not |
|---|---|---|
| Older Remote OK jobs through a hidden page | freehire | The site's robots.txt forbids it |
| LinkedIn, Indeed and other large boards | [JobSpy](https://github.com/speedyapply/JobSpy), [JobFunnel](https://github.com/PaulMcInnis/JobFunnel) | They block or forbid it. JobFunnel closed for this reason |
| Browsers, proxies, changing identity | [Scrapling](https://github.com/D4Vinci/Scrapling), Crawlee | These five sites offer open data. It is not needed |
| Comparing whole descriptions to find repeats | JobFunnel | Needs large libraries. Title and company are enough here |
| Learning the page layout from examples | [AutoScraper](https://github.com/alirezamika/autoscraper) | Four of five sites give structured data |
| A cache of pages | [requests-cache](https://github.com/requests-cache/requests-cache), [RSS-Bridge](https://github.com/RSS-Bridge/rss-bridge) | One run makes 16 requests |
| Checking every old link | jobtrawl, [changedetection.io](https://github.com/dgtlmoon/changedetection.io) | Hundreds of extra visits. `last_seen` gives a hint for free |

[price-parser](https://github.com/scrapinghub/price-parser), [extruct](https://github.com/scrapinghub/extruct) and [trafilatura](https://github.com/adbar/trafilatura) got only a short look: they solve problems this scraper does not have.

## An idea that failed its test

If a title is unclear but the description names several technologies, is it an IT job? It sounds right. On 480 labelled titles it found 3% more IT jobs, but made about three times as many mistakes: customer success and sales roles name technologies too. It is not in the code.

## How the results were checked

All checks were done on real listings from 24 December 2026. Unless it says otherwise, the labels were made by an AI assistant that read each title or text.

**IT filter.** Each time, 300 random titles were labelled before the filter saw them:

| | Kept titles that are IT | IT titles that were found |
|---|---|---|
| First version | 98% | 68% |
| Longer word lists | 97% | 79% |
| Word lists and the categories of the sites, on 300 other titles | 92% | 92% |

The categories find many more jobs and let in a few doubtful ones. Only categories that proved reliable count: "Cybersecurity" does, "Engineering" does not, because it can mean machines.

After each check, words from the missed titles were added to the lists. All 1,080 titles labelled during the work are now a test, so a change cannot make the filter worse unnoticed. The score on them is higher, but only the table above is fair, because the filter had not seen those titles.

**A check by a person.** Vladislav sorted 100 of the titles into IT, not IT and borderline, and looked up the ones he did not know. On the 85 clear titles, all 27 jobs that the filter kept were IT, and it found 27 of the 32 IT jobs (84%). That is a small sample, but it is the more careful one: in 4 titles he was right and the AI labels were not. The filter now knows the three kinds of titles it missed.

**Salaries.** All 156 different salaries found in descriptions were compared with the text. Every one was a real pay range. Four had US dollars instead of Canadian ones, which is fixed.

**Single amounts.** Some texts give one amount, not a range. They are read only in two clear forms: a label right before the amount ("Salary: €48,000"), or "per year" right after it in a sentence about the pay. The rule was built by reading the amounts in 4,317 listings from 29 December 2026, then tried on 1,713 others. There it found 16 amounts. 13 were the exact pay, and 3 were only a minimum, so minimums are left out now. In all 6,030 listings it finds 22 amounts, each compared with its text, and none is wrong. It is careful, so it misses some. Only 2 of the 22 are in the listings that the program normally reads, so few IT jobs get a salary this way.

**Skills.** About 220 random matches were read in context. One was wrong: the name of the employer, Snowflake. That is fixed too.
