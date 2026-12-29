"""Find facts in job texts: IT or not, skills, yearly salary.

The rule everywhere: a missing fact is better than a wrong one.
"""
import html
import re

from bs4 import BeautifulSoup


def any_of(*patterns):
    """One search for all patterns. Capital letters do not matter."""
    return re.compile("|".join(patterns), re.I)


# These words before "engineer": "Android Engineer", "Agent Platform Engineer"
KINDS_OF_ENGINEER = (
    "access management", "agent", "agentic", "algorithm", "android", "application", "automation", "autonomy",
    "compiler", "embedded", "embedded systems test", "firmware", "forward deployed", "infrastructure", "integration",
    "ios", "linux", "mobile", "monitoring", "native apps?", "network", "perception", "perception modell?ing",
    "platform", "product", "qa", "recovery", "reliability", "research", "solutions?", "staff", "support",
    "system performance", "(embedded )?systems?", "test automation", "web",
)
# A title is IT if it has one of these words...
# Word lists miss some titles, extend them when a wrong row shows up
IT_WORDS = any_of(
    # programming
    r"software(?! asset| factory|valid)",
    r"developer|programmer|entwickler|d\u00e9veloppeur",
    r"front.?end|back.?end|full.?stack",
    r"\bjava\b|\bpython\b|\bgolang\b|\bc\+\+",
    # engineers and architects
    rf"\b({'|'.join(KINDS_OF_ENGINEER)}) (platform )?engineer(?!ing)",
    r"\bengineer \(product\)",
    r"\bfde\b",  # forward deployed engineer
    r"(solutions?|technical|principal|enterprise|system|platform) architect",
    # data
    r"\bdata\b.*(engineer|scien|analy|platform|architect)",
    r"(engineer|analy).*\bdata\b",
    r"\bdata (lead|migration|quality)",
    r"\bvp data\b",
    r"donn\u00e9es",  # French for data
    r"analytics engineer|decision scientist",
    r"databricks",
    # AI
    r"machine learning|deep learning|\bml\b|\bllms?\b",
    r"\bai\b.*(engineer|architect|developer|consultant)",
    r"(applied|\bai) (research )?scientist",
    r"prompt (engineer|designer)",
    # cloud and operations
    r"\bcloud\b|\baws\b|\bkubernetes\b|openshift",
    r"\blinux\b|gitlab",
    r"dev(sec)?ops|mlops|devx|tech.?ops|observability",
    r"\bsre\b|site reliability|release engineering",
    r"systems? admin|sys.?admin|systemadministrat",
    r"\bdba\b|database",
    r"network operations|data center technician",
    # security
    r"cyber|secops|\bsiem\b|\bred team\b",
    r"information security|informationssicherheit|it.sicherheit",
    r"security (engineer|architect|expert|operations?|platform|lead|spe[cz]ialist|officer|analyst|researcher)",
    r"threat (detection|intelligence|emulation|hunt)",
    r"incident (response|and security)",
    # testing, design, support
    r"\bqa\b|\bsdet\b|test automation",
    r"\bu[ix]\b",
    r"service desk|help.?desk|1st level|technical consultant",
    # business systems
    r"salesforce.*(administrator|technical)",
    r"\bsap\b.*(consultant|architect|berater|engineer)",
    r"\berp\b|dynamics 365|\babacus\b",
    # "IT" itself
    r"information technology|informati[kc]",
    r"\bit.(infra|system|project|projekt)",
    r"\b(it|ict)\b.*(engineer|architect|consultant|spe[cz]ialist|technician|administrator|support|operations"
    r"|security|lead)",
    # leading an IT team
    r"engineering (manager|director|lead)",
    r"(head|director|vp|vice president|manager),? (of )?(software |platform |data )?engineering",
    r"\btech lead\b|\bsw team|scrum master|member of technical staff",
    r"technical program manager|competence center (ai|ki)\b",
    r"chief technology officer|\bcto\b(?! office|-)",
)
# ...unless it is about selling, hiring, machines or buildings...
NOT_IT_WORDS = any_of(
    r"\bsales\b(?!force)|account (executive|manager|director)|business developer|product manager",
    r"marketing|marketer|recruit|immobil|bausoftware|wohnungsbau",
    r"mechanical|electrical|thermal|propulsion|manufactur|\bc[nm][cm]\b|\basic\b", r"(process|mission) integration",
)
# ...but these are IT in any team: "Software Engineer, Marketing Technology"
SURELY_IT = any_of(
    r"software (engineer|developer|architect)", r"(front|back).?end (?!design)|full.?stack",
    r"data (engineer|scientist)|analytics engineer|\bdevops\b",
)
# Categories that the sites give their jobs. Only the ones that proved reliable: "Engineering"
# or "Technology" can also mean machines, and "Data" can be a sales team.
IT_TAGS = {"software development", "cybersecurity", "it security", "information security", "helpdesk",
           "system and network administration", "computer & network security", "data scientist",
           "it & data", "it", "information technology", "informatique", "web development"}

# Technologies: safe to look for in the whole description, because the names are unusual.
# Capital letters matter: "React" is a library, "react" is a verb. (?i:...) ignores them.
TECHNOLOGIES = {
    "Python": "(?i:python)",
    "Java": "(?i:java)",
    "JavaScript": "(?i:javascript)",
    "TypeScript": "(?i:typescript)",
    "Go": r"(?i:golang)|(?<=[,/(] )Go(?=[,/).]| and | or )|(?<=/)Go|Go(?=/| (?:[Dd]eveloper|[Ee]ngineer))",
    "Rust": "Rust",
    "C++": r"[Cc]\+\+",
    "C#": "C#",
    ".NET": r"\.NET|(?i:dotnet)",
    "PHP": r"PHP(?! ?\d{2})",  # "PHP 45,000" is money from the Philippines
    "Ruby": "Ruby",
    "Kotlin": "(?i:kotlin)",
    "Swift": r"SwiftUI|Swift(?=[,/)]| and | or )",
    "Scala": "Scala",
    "SQL": "(?:T-|PL/)?SQL",
    "React": r"React(?:\.?js|JS)?(?! (?:to|quickly)\b)",
    "Angular": "Angular",
    "Vue": r"Vue(?:\.?js|JS)?",
    "Node.js": r"(?i:node\.?js)",
    "Django": "(?i:django)",
    "Spring": r"Spring ?Boot|Spring(?=[,/)])",
    "PostgreSQL": "(?i:postgres(?:ql)?)",
    "MySQL": "(?i:mysql)",
    "MongoDB": "(?i:mongodb)",
    "Redis": "(?i:redis)",
    "Kafka": "Kafka",
    "Spark": r"(?:Apache |Py)Spark|Spark(?=[,/)])",
    "Snowflake": "Snowflake",
    "Databricks": "(?i:databricks)",
    "PyTorch": "(?i:pytorch)",
    "AWS": "AWS|Amazon Web Services",
    "Azure": "Azure",
    "Google Cloud": "GCP|Google Cloud",
    "Docker": "(?i:docker)",
    "Kubernetes": "(?i:kubernetes|k8s)",
    "Terraform": "(?i:terraform)",
    "Linux": "(?i:linux)",
}
# Topics: every second company calls itself "AI-driven" or "secure", so these count
# only in the title and the tags.
TOPICS = {
    "AI": "(?i:ai|llms?)",
    "Machine learning": "(?i:machine learning|ml)",
    "DevOps": r"(?i:\w*devops|sre)",
    "QA": "(?i:qa|testing|sdet)",
    "Security": r"(?i:\w*security|infosec|secops)",
}


def whole_word(pattern):
    """Also works for names that end in a symbol, like C++ or C#."""
    return re.compile(rf"(?<![\w+#])(?:{pattern})(?![\w+#])")


FIND_TECHNOLOGY = {name: whole_word(pattern) for name, pattern in TECHNOLOGIES.items()}
FIND_TOPIC = {name: whole_word(pattern) for name, pattern in TOPICS.items()}

AMOUNT = (r"\d{2,3}[.,\u00a0 ]\d{3}"  # 120,000 or 90.000 or 90 000
          r"|\d{5,6}"  # 120000
          r"|\d{2,3}(?= ?[-\u2013\u2014] ?\W?\d{2,3} ?k)"  # the 35 in 35-45k
          r"|\d{2,3}(?= ?k)")  # 45k
CENTS = r"(?:[.,]\d\d)?"
CURRENCY = r"(?:US|CA|AU|NZ|C|A)?\$|[\u20ac\u00a3]|USD|EUR|GBP|CAD|AUD|NZD|SGD|CHF|PLN"
# "$120,000 - $150,000", "between 90.000 EUR and 105.000 EUR", "£35-45k", "€107K – €160K"
SALARY = re.compile(
    rf"(?P<before>{CURRENCY})?\s?(?P<low>{AMOUNT}){CENTS}\s?(?P<low_k>k)?\s?(?P<middle>{CURRENCY})?"
    r"(?:\s?(?:/|per )\s?year)?"
    r"\s?(?:-|\u2013|\u2014|to|and|tot|en|bis|und)\s?"
    rf"(?:{CURRENCY})?\s?(?P<high>{AMOUNT}){CENTS}\s?(?P<high_k>k)?(?!\d|[.,]\d)\s?(?P<after>{CURRENCY})?", re.I)
# One amount: "Salary: €48,000", "($186,000/year)"
ONE_AMOUNT = re.compile(
    rf"(?P<before>{CURRENCY})?\s?(?P<low>{AMOUNT}){CENTS}\s?(?P<low_k>k)?(?!\d|[.,]\d)\s?(?P<after>{CURRENCY})?", re.I)
PAY_LABEL = re.compile(r"(salary|base pay|compensation)( for this (role|position))?( is|\s?:)\s?$", re.I)
ABOUT_PAY = re.compile(r"salary|base pay|compensation|for this (role|position)", re.I)
EACH_YEAR = re.compile(r"^\s?(/|per |a )\s?(year|yr|annum)\b|^\s?(annually|p\.a\.)", re.I)
# "up to £130,000", "from $108,000", "$220,000+" and one end of a range are not the exact pay
NOT_EXACT_BEFORE = re.compile(
    r"\bminimum\b|\b(from|to|over|than|least|about|around|approximately|average|at|ca\.?)\W*$"
    r"|[-\u2013\u2014]\s?$", re.I)
NOT_EXACT_AFTER = re.compile(
    r"^\+|^\s?(-|\u2013|\u2014|to\b|or more|and (up|above))|^.{0,30}\bfrom\b"
    rf"|^\s?({CURRENCY})\s?\d", re.I)
SIDE_MONEY = re.compile(r"^[^+,.&(]{0,30}\b(bonus|budget|stipend|allowance|commission|spend)\b", re.I)
SALES_TARGET = re.compile(r"\bote\b|on.target", re.I)
NOT_PAY = re.compile(r"bonus|budget|equity|funding|revenue|raised|stipend|commission", re.I)
PAY = re.compile(r"salary|\b(pay|wage|compensation)\b.{0,30}range|base pay", re.I)
OTHER_PERIOD = re.compile(
    r"^.{0,25}?\b(hour|hourly|hr|month|monthly|week|day|maand|monat|mois|uur|stunde)\b"
    r"|^[^.\d$\u20ac\u00a3]{0,80}\bper (hour|month|week|day)\b", re.I)  # further away, but about the same range
CURRENCY_CODES = {"$": "USD", "US$": "USD", "CA$": "CAD", "C$": "CAD", "AU$": "AUD", "A$": "AUD",
                  "NZ$": "NZD", "\u20ac": "EUR", "\u00a3": "GBP"}

# A bare "$" is not always American. Look at the words right before and after the range.
OTHER_DOLLARS = {"CAD": r"\bcan(?:ada|adian)?\b", "AUD": r"\baustralian?\b",
                 "NZD": r"\bnew zealand\b", "SGD": r"\bsingapore\b"}
AMERICAN = re.compile(r"\bU\.?S\.?A?\b|United States")


def clean(text):
    """Repair broken letters and codes like &amp;, then collapse extra spaces."""
    text = html.unescape(text or "").encode("utf-8", "ignore").decode()  # drop half letters
    try:  # UTF-8 that was read as Latin-1
        text = text.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass  # the text was not broken this way, keep it as it is
    return " ".join(text.replace("\u200b", "").split())  # \u200b is an invisible space


def plain_text(description):
    """Turn an HTML description into text. It is only read here, never saved."""
    description = description or ""
    if "&lt;" in description:  # some sites encode the HTML twice
        description = html.unescape(description)
    text = clean(BeautifulSoup(description, "html.parser").get_text(" "))
    # Remote OK adds a line with a code made from the reader's internet address
    return text.split("Please mention the word")[0]


def is_it(title, tags=""):
    if SURELY_IT.search(title):
        return True
    it_tag = any(tag.strip().lower() in IT_TAGS for tag in tags.split(","))
    return bool(IT_WORDS.search(title) or it_tag) and not NOT_IT_WORDS.search(title)


def find_skills(title, tags, text="", company=""):
    """Return the names of the skills, in the order of the lists above."""
    short = f"{title}, {tags}"
    # tags are often written in small letters, so also try them with a capital
    named = f"{short}, {', '.join(tag.strip().capitalize() for tag in tags.split(','))}, {text}"
    # "At Snowflake, we build..." names the employer, so there the title or tags must confirm it
    return ([name for name, pattern in FIND_TECHNOLOGY.items()
             if pattern.search(named) and (not pattern.search(company) or pattern.search(short))]
            + [name for name, pattern in FIND_TOPIC.items() if pattern.search(short)])


def yearly(salary):
    """Keep yearly salaries only: 0 means "not given", 26 is an hourly rate."""
    return round(salary) if salary and salary >= 10_000 else None


def to_number(amount, thousands):
    number = int(re.sub(r"\D", "", amount))
    return number * 1000 if thousands or number < 1000 else number


def which_dollar(words):
    if not AMERICAN.search(words):
        for code, country in OTHER_DOLLARS.items():
            if re.search(country, words, re.I):
                return code
    return "USD"


def which_currency(match, words):
    """Return the code of the currency of a pay range. The words around it help with a bare "$"."""
    signs = [sign.upper() for sign in (match["after"], match.groupdict().get("middle"), match["before"]) if sign]
    for sign in signs:
        if sign.isalpha():  # "$100,000 - $120,000 CAD" is Canadian: a written code is more exact than a sign
            return sign
    if not signs:
        return None
    return which_dollar(words) if signs[-1] == "$" else CURRENCY_CODES[signs[-1]]


def find_one_amount(text):
    """Return (amount, amount, currency) if the text clearly says that one amount is the yearly pay."""
    for match in ONE_AMOUNT.finditer(text):
        before, after = text[max(0, match.start() - 70):match.start()], text[match.end():]
        sentence = re.split(r"[.!?;\u2022]\s", before)[-1]
        currency = which_currency(match, before + " " + after[:15])
        amount = to_number(match["low"], match["low_k"])
        # Two clear forms: a label right before the amount, or "per year" right after it
        clear = PAY_LABEL.search(sentence) or (ABOUT_PAY.search(sentence) and EACH_YEAR.search(after))
        doubts = (NOT_PAY.search(sentence), SALES_TARGET.search(sentence + after[:15]), SIDE_MONEY.search(after),
                  NOT_EXACT_BEFORE.search(sentence), NOT_EXACT_AFTER.search(after), OTHER_PERIOD.search(after))
        if clear and currency and yearly(amount) and not any(doubts):
            return amount, amount, currency
    return None, None, None


def find_salary(text):
    """Return (lowest, highest, currency) of the first yearly pay range.

    Without a range, look for one clear amount. If there is none too, return three Nones.
    """
    for match in SALARY.finditer(text):
        before, after = text[max(0, match.start() - 70):match.start()], text[match.end():]
        currency = which_currency(match, before + " " + after[:15])
        if not currency or SALES_TARGET.search(before) or OTHER_PERIOD.search(after):
            continue
        # "eligible for a bonus. Pay range $90,000 - $99,000" is pay, "bonus $20,000 - $30,000" is not
        if NOT_PAY.search(before) and not PAY.search(before):
            continue
        thousands = match["low_k"] or match["high_k"]
        low, high = to_number(match["low"], thousands), to_number(match["high"], thousands)
        if low <= high <= low * 4:  # a wider "range" is probably two different numbers
            return low, high, currency
    return find_one_amount(text)
