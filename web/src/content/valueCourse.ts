/**
 * Value-investing course: original study notes on Buffett and Munger, organised by theme.
 * English first (the point is to read the originals in English), one Chinese line per section.
 * Quotes are kept to short phrases with their year; read the full context in the linked letter.
 */

export interface LessonSection {
  heading: string;
  body: string; // MiniMarkdown subset
  zh: string;
}

export interface LessonReading {
  year?: number; // Berkshire shareholder letter
  label?: string; // other source (book chapter, article)
  url?: string;
  focus: string;
}

export interface Lesson {
  id: string;
  number: number;
  title: string;
  titleZh: string;
  summary: string;
  summaryZh: string;
  sections: LessonSection[];
  readings: LessonReading[];
  terms: string[];
  questions: string[];
  exercise: { en: string; zh: string; href?: string; cta?: string };
}

export interface GlossaryTerm {
  id: string;
  en: string;
  zh: string;
  definition: string;
  source?: string;
}

const BRK = "https://www.berkshirehathaway.com";

export function letterUrl(year: number): string {
  return year <= 2003 ? `${BRK}/letters/${year}.html` : `${BRK}/letters/${year}ltr.pdf`;
}

export const LETTERS_INDEX_URL = `${BRK}/letters/letters.html`;
export const OWNERS_MANUAL_URL = `${BRK}/owners.html`;

export const LESSONS: Lesson[] = [
  {
    id: "how-to-study",
    number: 0,
    title: "How to Study Buffett and Munger",
    titleZh: "怎么学：三遍法和英文原文",
    summary: "Read the primary sources in English, three times, and always end on one of your own companies.",
    summaryZh: "读英文一手材料，读三遍，每次都落到自己的一家公司上。",
    sections: [
      {
        heading: "Why the originals, and why in English",
        body: "Buffett never wrote a book. Everything he actually said is in the **shareholder letters** (1965 onward), the **partnership letters** (1957–1970), a handful of articles, and the annual meeting Q&A. Books with his name on the cover were written or edited by other people.\n\nReading the letters in English has two benefits. First, translations flatten his tone: the jokes, the self-criticism and the careful qualifiers (\"usually\", \"in most cases\") are where the real rules live. Second, the letters are some of the clearest business English ever written: short sentences, plain words, concrete examples. They are an excellent way to build the vocabulary you need for finance work in English.",
        zh: "巴菲特没写过书，一手材料只有信、文章和股东大会；读英文原文既保留了他的限定语，也是很好的商务英语材料。",
      },
      {
        heading: "The three-pass method",
        body: "1. **Pass one – read straight through.** Start with the 1977 letter and read 3–5 letters a week. Do not take notes. After each letter write **one English sentence**: what did he most want to say this year?\n2. **Pass two – read by theme.** Go back through the letters with the eight themes in this course. For each theme, collect his arguments from different years into one card.\n3. **Pass three – read with a case.** Take one company you own or follow and re-read the relevant letters with concrete questions: what is its moat, what are its owner earnings, how does management allocate capital?\n\nAfter that, read each new letter when it comes out (late February) and re-read one old letter.",
        zh: "第一遍通读，每封信写一句英文；第二遍按八个主题做卡片；第三遍带着自己的案例读；之后每年读新信。",
      },
      {
        heading: "How to read a letter in English",
        body: "- Read a section once without stopping, even when words are unclear.\n- On the second read, look up only the words that block the meaning. Add them to the glossary in your own words.\n- Write your one-sentence summary **in English first**, then check it against a Chinese translation if you want.\n- Copy at most one short sentence per letter as a quote, with the year. Quotes are an index, not a rule: always keep the condition that comes with them.",
        zh: "第一遍不查词；第二遍只查卡住意思的词；先用英文写摘要；摘句最多一句并注明年份，保留前提条件。",
      },
      {
        heading: "How you know it worked",
        body: "Not the number of passes. Check four things each quarter:\n- You can explain all eight themes in five minutes without notes, with one Berkshire example each.\n- Every individual stock you hold has a complete thesis card.\n- For every purchase you can say how much of the price is paid for **today's earning power** and how much for **growth** (lesson 5 and the calculator).\n- For six months, you have not made a trade outside your rules because someone else said \"buy now\" or \"get out\".",
        zh: "检验看四条：能讲清八个主题、个股都有逻辑卡、每笔买入能说出基本面覆盖比例、半年没有因别人建议做规则外操作。",
      },
    ],
    readings: [
      { label: "All shareholder letters (official site)", url: LETTERS_INDEX_URL, focus: "Bookmark this page. Start with 1977." },
      { label: "An Owner's Manual", url: OWNERS_MANUAL_URL, focus: "Berkshire's owner-related business principles in one place." },
      { year: 1977, focus: "The first letter of pass one. Notice the four tests for buying a stock." },
    ],
    terms: ["intrinsic-value", "circle-of-competence", "owner-earnings"],
    questions: [
      "In one English sentence: why read primary sources instead of quote collections?",
      "Which time of the week will you protect for reading, and how many letters per week is realistic for you?",
      "Pick the one company you will use as your case for pass three. Why that one?",
    ],
    exercise: {
      en: "Open the letters tracker, read the 1977 letter, and write your first one-sentence summary in English.",
      zh: "打开股东信进度表，读 1977 年的信，用英文写第一句摘要。",
      href: "/value/letters",
      cta: "Open the letters tracker",
    },
  },
  {
    id: "own-a-business",
    number: 1,
    title: "A Stock Is Part of a Business",
    titleZh: "买股票就是买公司的一部分",
    summary: "Judge a stock the way you would judge buying the whole company: by the business, not by the price chart.",
    summaryZh: "像买下整家公司一样判断一只股票：看生意，不看价格走势。",
    sections: [
      {
        heading: "The core idea",
        body: "A share is a fractional ownership of a real business. Its long-run value depends on the cash the business produces, not on what other people will pay for the share next month. If you would not want to own the whole company at this price, you should not want to own a small piece of it either.\n\nThis sounds obvious, but it changes what you look at. Price charts, volume and market commentary tell you about other investors. Revenue, margins, returns on capital and the honesty of management tell you about the business.",
        zh: "股票是一家真实公司的一部分所有权；长期价值取决于公司产生的现金，而不是下个月别人出什么价。",
      },
      {
        heading: "Buffett's four tests",
        body: "In the 1977 letter he describes what makes him commit a large amount of money to a stock. Paraphrased, the business must be:\n1. one he can **understand**;\n2. with **favorable long-term prospects**;\n3. run by **honest and competent** people;\n4. available at a **very attractive price**.\n\nThe order matters. Price comes last: a cheap price cannot rescue a business you do not understand or people you cannot trust. Lessons 2 to 6 of this course are, in effect, one lesson per test.",
        zh: "1977 年信里的四条：看得懂、长期前景好、管理层诚实能干、价格很有吸引力；价格排在最后。",
      },
      {
        heading: "What this means for an index investor",
        body: "Owning an index fund is owning a slice of hundreds of businesses at once. In the 1996 letter Buffett says that most investors who do not want to analyse companies are best served by a **low-cost index fund**. That is not a contradiction of value investing; it is value investing for people who admit what they do not know.\n\nThe practical split: keep the core of a portfolio in broad indexes, and use individual stocks only where you can actually do the four tests.",
        zh: "1996 年信：不想研究公司的人最好买低成本指数基金；核心仓放指数，个股只放在能做完四项检验的地方。",
      },
    ],
    readings: [
      { year: 1977, focus: "The four tests for buying a stock; why the textile business was hard." },
      { year: 1996, focus: "Index funds for the know-nothing investor; the circle of competence." },
      { label: "An Owner's Manual, principle 1", url: OWNERS_MANUAL_URL, focus: "Partners, not shareholders: how Berkshire wants owners to think." },
    ],
    terms: ["intrinsic-value", "index-fund", "return-on-capital"],
    questions: [
      "Describe one company you own in three sentences without mentioning its share price.",
      "Which of the four tests is hardest for you to judge, and why?",
      "Would you buy the whole of that company at today's market value? What would you need to know first?",
    ],
    exercise: {
      en: "For one company you own, write the four tests as four short paragraphs. If one paragraph is empty, that is your next research task.",
      zh: "给自己持有的一家公司按四项检验各写一段；写不出来的那一段，就是下一步要研究的。",
    },
  },
  {
    id: "circle-of-competence",
    number: 2,
    title: "Circle of Competence",
    titleZh: "能力圈",
    summary: "The size of your circle matters less than knowing exactly where its edge is.",
    summaryZh: "能力圈大小不重要，重要的是清楚边界在哪里。",
    sections: [
      {
        heading: "Knowing what you do not know",
        body: "The 1996 letter puts it simply: you do not have to be an expert on every company, only on the ones you choose, and **the size of the circle is not very important; knowing its boundaries is vital**.\n\nA company is inside your circle when you can explain how it makes money, why customers keep coming back, what could hurt it, and roughly what it will look like in ten years. If you can only explain why the stock went up, it is outside.",
        zh: "能讲清它怎么赚钱、客户为什么回头、什么会伤到它、十年后大概什么样，才算在圈内；只能讲清股价为什么涨，就在圈外。",
      },
      {
        heading: "The 'too hard' pile",
        body: "Munger often described Berkshire as having three boxes: yes, no, and **too hard**. Most ideas go into the too-hard box, and that is fine. Investing is not like school, where you must answer every question. You are allowed to skip almost every pitch and wait for the few you understand.\n\nBuffett avoided most technology companies for decades for this reason, and said so openly. He later bought Apple when he felt he understood it as a consumer business.",
        zh: "芒格的三个盒子：是、否、太难；大部分想法放进“太难”是正常的，不必每题都答。",
      },
      {
        heading: "Expanding the circle slowly",
        body: "A circle grows through work, not through confidence. A useful test: could you write a one-page memo explaining the business to a smart friend who knows nothing about it, including the main risk? If yes, the company is a candidate. If the memo keeps turning into a story about the share price or a macro theme, stop.\n\nYour job background is part of your circle. Someone who has worked in crypto compliance, for example, can judge some things about that industry far better than an average investor, and should also know which parts of it remain a black box.",
        zh: "能力圈靠研究扩大：能给外行朋友写一页说明（含主要风险）才算候选；自己的职业经历也是能力圈的一部分。",
      },
    ],
    readings: [
      { year: 1996, focus: "The circle of competence and its boundaries; 'not complex, though far from easy'." },
      { year: 1999, focus: "A bad year next to the tech boom, and staying inside the circle anyway." },
      { label: "Poor Charlie's Almanack – Munger's talks", focus: "The 'too hard' box and inverting problems." },
    ],
    terms: ["circle-of-competence", "too-hard-pile", "inversion"],
    questions: [
      "List three industries inside your circle and three outside it. What is the evidence for each?",
      "Pick one stock you own. Could you write the one-page memo today? What section would be weakest?",
      "What part of your own work experience gives you an edge that most investors do not have?",
    ],
    exercise: {
      en: "Write a one-page 'my circle of competence' memo in English: inside, outside, and how you plan to expand it in the next year.",
      zh: "用英文写一页“我的能力圈”：圈内、圈外、明年打算怎么扩大。",
    },
  },
  {
    id: "moat",
    number: 3,
    title: "Moats: Durable Competitive Advantage",
    titleZh: "护城河：持久的竞争优势",
    summary: "A great business earns high returns on capital and can defend them for a long time.",
    summaryZh: "好生意能长期赚取高资本回报，而且守得住。",
    sections: [
      {
        heading: "The economic castle",
        body: "Buffett describes a great business as an **economic castle protected by a moat**. High profits attract competitors, the way a castle attracts attackers. The moat is whatever stops them: a brand customers trust, low costs nobody can match, switching costs, network effects, or a licence.\n\nThe key word is **durable**. Many companies earn high returns for a few years. Few still earn them in ten or twenty. The question is not \"is it good now?\" but \"is the moat getting wider or narrower each year?\"",
        zh: "高利润会吸引竞争者，护城河是挡住他们的东西；关键是“持久”，要问护城河在变宽还是变窄。",
      },
      {
        heading: "Great, good and gruesome",
        body: "The 2007 letter sorts businesses into three kinds:\n- **Great**: high returns on capital and little need for new capital to grow. See's Candies is the classic example: it needed very little extra money while its profits rose for decades.\n- **Good**: earns attractive returns but must reinvest heavily to grow, like a regulated utility.\n- **Gruesome**: grows fast, needs huge capital, and earns little or nothing. Airlines are his favourite example.\n\nGrowth alone tells you nothing. Growth that needs little capital is wonderful; growth that eats capital can destroy value.",
        zh: "2007 年信：好生意分三类，伟大、良好、糟糕；增长本身不说明问题，关键看增长需要多少资本。",
      },
      {
        heading: "Signs to look for",
        body: "- Return on equity or capital that stays high through a full business cycle, **without heavy debt**.\n- Pricing power: the company can raise prices without losing customers.\n- Gross margins that are stable or rising while competitors come and go.\n- Management that talks about the moat, not only about next quarter.\n\nAnd the inverse: when a company needs constant price cuts, heavy marketing or acquisitions just to keep its position, the moat is probably shrinking.",
        zh: "迹象：整个周期内资本回报都高且不靠杠杆、有定价权、毛利率稳定；需要不断降价或并购才能守住位置，说明护城河在缩小。",
      },
    ],
    readings: [
      { year: 2007, focus: "Great, good and gruesome businesses; See's Candies; enduring advantage." },
      { year: 1983, focus: "Appendix on economic goodwill: why See's is worth far more than its book value." },
      { year: 1991, focus: "Franchises versus ordinary businesses." },
    ],
    terms: ["moat", "pricing-power", "return-on-capital", "economic-goodwill"],
    questions: [
      "What is the moat of a company you own, in one sentence? Is it getting wider or narrower?",
      "Is that company 'great', 'good' or 'gruesome' in the 2007 sense? Use its capital spending to argue.",
      "What would a competitor with unlimited money do to attack it, and would it work?",
    ],
    exercise: {
      en: "Find five years of return on equity and capital expenditure for one company. Does growth need a lot of new capital?",
      zh: "查一家公司五年的净资产收益率和资本开支：它的增长需要很多新资本吗？",
    },
  },
  {
    id: "capital-allocation",
    number: 4,
    title: "Management and Capital Allocation",
    titleZh: "管理层与资本配置",
    summary: "What management does with the cash the business produces decides a large part of your return.",
    summaryZh: "管理层怎么用公司赚到的钱，决定了你回报的很大一部分。",
    sections: [
      {
        heading: "Five things a company can do with its cash",
        body: "Every year a profitable company has to decide what to do with its earnings: **reinvest** in the existing business, **acquire** other businesses, **pay down debt**, **pay dividends**, or **buy back shares**. Over ten years these choices compound. Two companies with the same profits can produce very different results for owners.\n\nBuffett often says a CEO is also, whether he likes it or not, a capital allocator, and that many CEOs reach the top for skills that have nothing to do with allocating capital.",
        zh: "利润有五种用法：再投资、并购、还债、分红、回购；十年下来，这些选择的复利差别很大。",
      },
      {
        heading: "The retained-earnings test",
        body: "In the 1980s letters he proposes a simple test: a company should keep a dollar of earnings only if it can turn it into **at least a dollar of market value** for owners over time. If it cannot, the dollar should be paid out.\n\nThe 1984 letter discusses dividend policy in these terms, and Berkshire's owner's manual repeats it. The 2012 letter explains, with a worked example, why Berkshire itself pays no dividend while it can still reinvest at good rates.",
        zh: "留存收益检验：公司留下一块钱，长期要为股东创造至少一块钱的市值，否则应该分掉。",
      },
      {
        heading: "Buybacks: good only at the right price",
        body: "Share repurchases increase each remaining owner's slice. But the 2011 letter sets two conditions: the company has enough cash for its needs, and the shares are **selling below intrinsic value**, conservatively estimated. Buying back shares above value transfers money from the owners who stay to the owners who sell.\n\nWhen you read a company's report, check whether buybacks happened when the shares were cheap or when they were popular.",
        zh: "2011 年信：回购只有在现金充裕且股价低于内在价值时才是好事；高于价值回购是在损害留下来的股东。",
      },
      {
        heading: "Judging management",
        body: "Look at what they did, not what they said: past acquisitions (did they pay off?), how they talk about mistakes, how they are paid, and whether they treat shareholders as partners. A useful habit is to read the chairman's letters of the same company over five years and see whether the promises match the results.",
        zh: "看管理层做了什么而不是说了什么：过往并购、怎么谈错误、怎么拿薪酬；连读五年的致股东信，对照承诺和结果。",
      },
    ],
    readings: [
      { year: 1984, focus: "Dividend policy and the test for retained earnings." },
      { year: 2011, focus: "When share repurchases make sense." },
      { year: 2012, focus: "Why Berkshire does not pay a dividend; the sell-off alternative." },
      { year: 1989, focus: "The 'institutional imperative': why managers drift toward bad uses of cash." },
    ],
    terms: ["capital-allocation", "retained-earnings", "buyback", "institutional-imperative"],
    questions: [
      "For one company you own, what did it do with its cash in the last five years? Rank the five uses.",
      "Did its buybacks happen at cheap or expensive prices?",
      "Find one promise in a past annual report and check whether it came true.",
    ],
    exercise: {
      en: "Build a five-year table: net profit, dividends, buybacks, acquisitions, capital expenditure. What does management actually prioritise?",
      zh: "做一张五年表：净利润、分红、回购、并购、资本开支；管理层实际在优先做什么？",
    },
  },
  {
    id: "owner-earnings",
    number: 5,
    title: "Owner Earnings and Intrinsic Value",
    titleZh: "所有者盈余与内在价值",
    summary: "Value is the cash a business can hand to its owners over its life, discounted to today.",
    summaryZh: "价值是公司一生能交给股东的现金，折算到今天。",
    sections: [
      {
        heading: "Intrinsic value",
        body: "Berkshire's owner's manual defines **intrinsic value** as the discounted value of the cash that can be taken out of a business during its remaining life. It is an estimate, not a precise number, and two careful people will get different answers. That is fine. The goal is to be roughly right, not precisely wrong.\n\nBook value, by contrast, measures what has been put in, not what can be taken out. A great business is usually worth far more than its book value; a poor one can be worth less.",
        zh: "内在价值是公司剩余寿命里能拿出来的现金的折现值；它是估计，宁可大致正确，不要精确地错误。",
      },
      {
        heading: "Owner earnings",
        body: "Reported profit is not the same as cash owners can take. In the appendix to the **1986** letter Buffett defines **owner earnings** roughly as:\n\n**reported earnings + depreciation and amortisation − the capital spending needed to keep the business's competitive position and volume**.\n\nThe last item is a judgement call, and that is the point: it forces you to ask how much of the cash flow must be spent just to stand still. If you cannot tell, use all capital spending; it is conservative.",
        zh: "1986 年信附录：所有者盈余 ≈ 利润 + 折旧摊销 − 维持竞争地位所需的资本开支；分不清就用全部资本开支，偏保守。",
      },
      {
        heading: "How much of your price is paid for today?",
        body: "A simple split turns this into a number you can use:\n\n**price = value of today's earning power + premium for growth**\n\n- Value of today's earning power ≈ normalised owner earnings ÷ your required return, plus net cash.\n- With a 10% required return, a no-growth business is worth about **10 times** its owner earnings.\n- **Fundamental coverage** = that value ÷ market value. The rest is what you pay for growth that has not happened yet.\n\nA stock at 40 times earnings has about 25% coverage: three quarters of the price is a bet on the future. That is not automatically wrong, but you should know exactly what growth you are paying for.",
        zh: "价格 = 今天赚钱能力的价值 + 增长溢价；基本面覆盖比例 = 不增长价值 ÷ 市值，剩下的是在为还没发生的增长付钱。",
      },
      {
        heading: "Clean the earnings first",
        body: "Before dividing by anything, remove one-off items: gains from selling assets, investment income from stakes in other companies, unusual subsidies. A company whose profit includes a large one-time investment gain can look twice as cheap as it really is. Always check the cash flow statement against the income statement.",
        zh: "先清理利润：剔除卖资产收益、参股投资收益、一次性补贴；用现金流量表核对利润表。",
      },
    ],
    readings: [
      { year: 1986, focus: "Appendix: owner earnings and the Scott Fetzer purchase." },
      { year: 1983, focus: "Appendix on goodwill; intrinsic value versus book value." },
      { label: "An Owner's Manual, intrinsic value section", url: OWNERS_MANUAL_URL, focus: "The official definition." },
      { year: 2000, focus: "The 'bird in the hand' test for valuing any asset." },
    ],
    terms: ["intrinsic-value", "owner-earnings", "maintenance-capex", "book-value", "discount-rate", "fundamental-coverage"],
    questions: [
      "Why does Buffett add back depreciation but subtract maintenance capital spending?",
      "For one company, what one-off items would you remove from last year's profit?",
      "At today's price, what percentage of the market value is covered by today's earning power?",
    ],
    exercise: {
      en: "Use the calculator: fill in the buy-side breakdown for one company and read off its fundamental coverage ratio.",
      zh: "用计算器给一家公司做买入拆解，得出基本面覆盖比例。",
      href: "/value/calculator",
      cta: "Open the calculator",
    },
  },
  {
    id: "margin-of-safety",
    number: 6,
    title: "Margin of Safety",
    titleZh: "安全边际",
    summary: "Pay a price low enough that you are fine even when your estimate is wrong.",
    summaryZh: "付一个足够低的价格，让自己即使估错了也没事。",
    sections: [
      {
        heading: "Graham's central idea",
        body: "Benjamin Graham closes *The Intelligent Investor* (chapter 20) by calling **margin of safety** the central concept of investing. Because value is always an estimate, you need a gap between the price you pay and the value you estimate. The gap absorbs your mistakes and bad luck.\n\nBuffett's version: when you build a bridge for 10,000-pound trucks, you design it to carry 30,000 pounds. The same applies to buying a business.",
        zh: "格雷厄姆《聪明的投资者》第 20 章：安全边际是投资的核心；价值是估计，价格和价值之间的差距用来吸收错误和坏运气。",
      },
      {
        heading: "Risk is permanent loss, not volatility",
        body: "The 1993 letter rejects the academic definition of risk as price volatility (beta). Buffett defines risk as the **possibility of loss or injury**: the chance that, over your holding period, you lose purchasing power. A stock that falls 50% but whose business keeps growing has not made you poorer in that sense. A stock that never moves but whose business is slowly dying has.\n\nThis is also how to read \"rule number one: never lose money\". It means avoid **permanent** loss, which is exactly what a margin of safety protects against.",
        zh: "1993 年信：风险是永久损失购买力的可能，不是波动；“永远不要亏钱”说的是避免永久性损失。",
      },
      {
        heading: "Value and growth are not opposites",
        body: "The 1992 letter says the usual split between \"value\" and \"growth\" investing is fuzzy thinking: growth is simply one input when you estimate value, and it can add or subtract. A margin of safety does not mean only buying low price-to-earnings stocks. It means the price is well below a value estimate that already includes realistic growth.\n\nIn practice, use three scenarios. If the **bear case** still does not lose much money, and the **base case** clearly beats what an index fund would give you, the margin is probably there.",
        zh: "1992 年信：价值和成长不对立，增长只是估值的一个输入；用三情景：悲观不亏大钱、中性明显好于指数，才算有安全边际。",
      },
    ],
    readings: [
      { label: "The Intelligent Investor, chapter 20", focus: "\"Margin of Safety\" as the central concept of investment." },
      { year: 1992, focus: "Value versus growth; intrinsic value as discounted cash." },
      { year: 1993, focus: "Risk defined as loss or injury, not volatility." },
      { label: "The Superinvestors of Graham-and-Doddsville (1984)", focus: "Evidence that buying below value is not just luck." },
    ],
    terms: ["margin-of-safety", "permanent-loss", "beta", "scenario-analysis"],
    questions: [
      "In your bear case for one company, how much would you lose over ten years?",
      "Explain the bridge analogy in your own words.",
      "Why is volatility a poor measure of risk for a long-term owner? When might it still matter?",
    ],
    exercise: {
      en: "Fill in the ten-year scenarios in the calculator. Does the bear case lose money? Does the base case beat 10% a year?",
      zh: "在计算器里填十年三情景：悲观情景亏钱吗？中性情景年化超过 10% 吗？",
      href: "/value/calculator",
      cta: "Open the calculator",
    },
  },
  {
    id: "mr-market",
    number: 7,
    title: "Mr. Market",
    titleZh: "市场先生",
    summary: "The market is there to serve you, not to instruct you.",
    summaryZh: "市场是来为你服务的，不是来指导你的。",
    sections: [
      {
        heading: "Graham's allegory",
        body: "Imagine you own a share of a private business with a partner called **Mr. Market**. Every day he offers to buy your share or sell you his, at a price that depends on his mood. Some days he is euphoric and quotes a silly high price; other days he is depressed and quotes a silly low one. You are free to ignore him.\n\nGraham tells this story in chapter 8 of *The Intelligent Investor*; Buffett retells it in the **1987** letter. The lesson: price quotes are information about Mr. Market's mood, and an opportunity when they are far from value. They are not information about the business.",
        zh: "格雷厄姆第 8 章、巴菲特 1987 年信：市场先生每天报价，取决于他的情绪；报价是机会，不是关于公司的信息。",
      },
      {
        heading: "Fear and greed, with conditions",
        body: "\"Be fearful when others are greedy and greedy when others are fearful\" is real, but it only works when you **know what the thing is worth**. Without a value estimate, doing the opposite of the crowd is just another emotion.\n\nThe October 2008 *New York Times* piece \"Buy American. I Am.\" shows the condition in action: he explains why he was buying American stocks in a panic, based on long-term earning power, while admitting he could not predict short-term moves.",
        zh: "“别人贪婪我恐惧”的前提是知道东西值多少钱；2008 年《纽约时报》文章是这句话的真实上下文。",
      },
      {
        heading: "Trend following versus Mr. Market",
        body: "The quant section of this workbench runs **trend-following** rules: hold when the price is above its moving average, sell when below. That is the opposite philosophy: it follows Mr. Market's mood instead of exploiting it. Both can be studied honestly.\n\nThe backtests here show what each costs. Trend filters cut drawdowns a lot, but on A-share broad indexes they mostly lagged buy-and-hold after 2019. A value investor would ask a different question at the same moment: is the index cheaper or dearer than its earning power? Keep both views, and decide in advance which one your rules follow for which part of the portfolio.",
        zh: "工作台里的趋势跟踪跟随市场先生的情绪，价值投资利用它；两种思路都可以研究，但要事先在规则里定好哪部分仓位按哪种来。",
      },
    ],
    readings: [
      { year: 1987, focus: "Mr. Market, retold; why quotes should not drive decisions." },
      { label: "The Intelligent Investor, chapter 8", focus: "The investor and market fluctuations." },
      { label: "Buy American. I Am. (NYT, Oct 2008)", focus: "The real context of 'greedy when others are fearful'." },
      { year: 2008, focus: "The letter written after the crisis year." },
    ],
    terms: ["mr-market", "market-timing", "drawdown"],
    questions: [
      "When the price of something you own falls 30%, what are the first three things you check?",
      "Describe a time you acted on Mr. Market's mood. What happened?",
      "Which part of your portfolio follows trend rules, and which follows value? Is that written down?",
    ],
    exercise: {
      en: "Open the quant page. All broad indexes are currently below their 200-day average. Write one paragraph each: what the trend view says, and what a value view would need to know before acting.",
      zh: "打开量化页：宽基指数都在 200 日线下方。分别写一段：趋势视角怎么说，价值视角在行动前还需要知道什么。",
      href: "/quant",
      cta: "Open the quant page",
    },
  },
  {
    id: "mistakes",
    number: 8,
    title: "Mistakes and Misjudgment",
    titleZh: "错误与误判心理",
    summary: "Study your own errors more carefully than other people's successes.",
    summaryZh: "研究自己的错误，比研究别人的成功更用心。",
    sections: [
      {
        heading: "Buffett's list of his own mistakes",
        body: "The **1989** letter contains a section on the mistakes of Berkshire's first twenty-five years. Among them: buying Berkshire itself, a declining textile business, because it looked cheap; the idea that a bad business at a low price is a bargain (the \"cigar butt\" approach); and, worse, **mistakes of omission**, the great businesses he understood but did not buy.\n\nWhat makes the letters useful is that the mistakes are written down, with numbers. Very few investors do this.",
        zh: "1989 年信：前 25 年的错误清单，包括因为便宜买下衰落的纺织厂、“烟蒂”思路，以及看懂了却没买的“遗漏的错误”。",
      },
      {
        heading: "Munger on human misjudgment",
        body: "Munger's talk on the **psychology of human misjudgment** lists the mental tendencies that make smart people decide badly. Several matter directly for investors:\n- **Social proof**: doing what others around you are doing.\n- **Commitment and consistency**: defending a position because you already took it.\n- **Incentive-caused bias**: believing advice that pays the adviser.\n- **Availability**: overweighting what is vivid or recent.\n\nHis remedy is **inversion**: ask how this could fail, and avoid those paths, before asking how it could succeed.",
        zh: "芒格的人类误判心理学：社会认同、承诺一致、激励偏差、易得性；解药是逆向思考，先问会怎么失败。",
      },
      {
        heading: "Turning this into a habit",
        body: "- Before each purchase, write the thesis and the **evidence that would prove it wrong**. Sell when the thesis breaks, not when the price falls.\n- Keep a noise log: every \"buy now\" or \"get out\" you hear, and what you did. Review it monthly.\n- Once a year, compare what you predicted with what happened. Was the error in the facts or in your judgement?\n\nThe 2014 letters, written by Buffett and Munger for Berkshire's fiftieth anniversary, are a good final read for this lesson: both look back on what worked, what did not, and why.",
        zh: "习惯：买前写好证伪条件；记噪音日志每月复盘；每年对照预测和结果，分清错在事实还是判断。",
      },
    ],
    readings: [
      { year: 1989, focus: "Mistakes of the first twenty-five years (a condensed version)." },
      { year: 2014, focus: "Fifty-year review by Buffett, plus Munger's 'Vice Chairman's Thoughts'." },
      { label: "The Psychology of Human Misjudgment (Munger, 1995)", focus: "The list of tendencies; collected in Poor Charlie's Almanack." },
    ],
    terms: ["mistakes-of-omission", "cigar-butt", "social-proof", "inversion", "falsification"],
    questions: [
      "Write down your biggest investing mistake. Was it a fact you got wrong or a judgement?",
      "Which of Munger's tendencies do you see most often in yourself?",
      "For one holding, what single piece of evidence would make you sell?",
    ],
    exercise: {
      en: "Write a one-page review in English of one past investment decision: thesis, what happened, error in facts or judgement, what you changed.",
      zh: "用英文写一页对过去某个投资决定的复盘：当时的逻辑、结果、错在事实还是判断、之后改了什么。",
    },
  },
];

export const GLOSSARY: GlossaryTerm[] = [
  { id: "intrinsic-value", en: "intrinsic value", zh: "内在价值", definition: "The discounted value of the cash that can be taken out of a business during its remaining life.", source: "Owner's Manual" },
  { id: "owner-earnings", en: "owner earnings", zh: "所有者盈余", definition: "Reported earnings plus depreciation and amortisation, minus the capital spending needed to maintain the business.", source: "1986 letter, appendix" },
  { id: "maintenance-capex", en: "maintenance capital expenditure", zh: "维持性资本开支", definition: "Spending needed just to keep the business's current position and volume, as opposed to spending for growth." },
  { id: "fundamental-coverage", en: "fundamental coverage", zh: "基本面覆盖比例", definition: "This workbench's term: the no-growth value of a business divided by its market value. The rest of the price pays for growth." },
  { id: "margin-of-safety", en: "margin of safety", zh: "安全边际", definition: "The gap between the estimated value and the price paid, which absorbs errors and bad luck.", source: "The Intelligent Investor, ch. 20" },
  { id: "mr-market", en: "Mr. Market", zh: "市场先生", definition: "Graham's image of the market as a moody partner who quotes a new price every day.", source: "1987 letter; The Intelligent Investor, ch. 8" },
  { id: "circle-of-competence", en: "circle of competence", zh: "能力圈", definition: "The set of businesses you can genuinely understand. Knowing its boundary matters more than its size.", source: "1996 letter" },
  { id: "too-hard-pile", en: "too-hard pile", zh: "“太难”那一堆", definition: "Munger's name for ideas you cannot evaluate. Putting most ideas there is normal." },
  { id: "moat", en: "moat", zh: "护城河", definition: "A durable competitive advantage that protects a business's high returns from competitors.", source: "2007 letter" },
  { id: "pricing-power", en: "pricing power", zh: "定价权", definition: "The ability to raise prices without losing customers." },
  { id: "economic-goodwill", en: "economic goodwill", zh: "经济商誉", definition: "The value of a business above its tangible assets, coming from its ability to earn high returns.", source: "1983 letter, appendix" },
  { id: "return-on-capital", en: "return on capital", zh: "资本回报率", definition: "Profit earned per unit of capital invested in the business; the core measure of business quality." },
  { id: "book-value", en: "book value", zh: "账面价值", definition: "Assets minus liabilities on the balance sheet: what has been put in, not what can be taken out." },
  { id: "discount-rate", en: "discount rate / required return", zh: "折现率 / 要求回报率", definition: "The return you demand, used to turn future cash into today's value. This workbench defaults to 10%." },
  { id: "capital-allocation", en: "capital allocation", zh: "资本配置", definition: "Deciding how to use earnings: reinvest, acquire, repay debt, pay dividends or buy back shares." },
  { id: "retained-earnings", en: "retained earnings", zh: "留存收益", definition: "Profit the company keeps instead of paying out. Should create at least a dollar of value per dollar kept.", source: "1984 letter" },
  { id: "buyback", en: "share repurchase / buyback", zh: "股份回购", definition: "A company buying its own shares. Helpful to remaining owners only below intrinsic value.", source: "2011 letter" },
  { id: "institutional-imperative", en: "institutional imperative", zh: "机构惯性", definition: "The tendency of organisations to resist change, spend available cash and imitate peers.", source: "1989 letter" },
  { id: "permanent-loss", en: "permanent loss of capital", zh: "永久性损失", definition: "A loss that does not come back because the business itself was worth less than you paid." },
  { id: "beta", en: "beta", zh: "贝塔系数", definition: "An academic measure of a stock's volatility relative to the market. Buffett rejects it as a measure of risk.", source: "1993 letter" },
  { id: "scenario-analysis", en: "scenario analysis", zh: "情景分析", definition: "Estimating outcomes under bear, base and bull assumptions instead of one forecast." },
  { id: "market-timing", en: "market timing", zh: "择时", definition: "Trying to buy before rises and sell before falls based on market forecasts." },
  { id: "drawdown", en: "drawdown", zh: "回撤", definition: "The fall from a previous peak to a later low, in percent." },
  { id: "index-fund", en: "index fund", zh: "指数基金", definition: "A low-cost fund that owns a whole market index. Buffett's recommendation for most investors.", source: "1996 letter" },
  { id: "mistakes-of-omission", en: "mistakes of omission", zh: "遗漏的错误", definition: "Good opportunities you understood but did not act on. Invisible in the accounts, but costly.", source: "1989 letter" },
  { id: "cigar-butt", en: "cigar-butt investing", zh: "烟蒂投资", definition: "Buying a poor business only because it is very cheap, hoping for one last puff of value.", source: "1989 letter" },
  { id: "social-proof", en: "social proof", zh: "社会认同", definition: "Doing something because people around you are doing it.", source: "Munger, 1995" },
  { id: "inversion", en: "inversion", zh: "逆向思考", definition: "Solving a problem backwards: first ask what would cause failure, then avoid it." },
  { id: "falsification", en: "falsification condition", zh: "证伪条件", definition: "Evidence, written down in advance, that would show your thesis is wrong. The trigger for selling." },
  { id: "float", en: "insurance float", zh: "保险浮存金", definition: "Premiums an insurer holds before paying claims. Berkshire's low-cost source of investable money." },
  { id: "look-through-earnings", en: "look-through earnings", zh: "透视盈余", definition: "Your share of the earnings of companies you hold stakes in, including the part they do not pay out." },
];

export const GLOSSARY_BY_ID = Object.fromEntries(GLOSSARY.map((term) => [term.id, term]));

export const STUDY_PLAN = [
  { stage: "1 · Foundation", period: "2027-01 – 03", read: "Letters pass one from 1977; The Intelligent Investor ch. 8 and 20", practice: "Thesis card: is the profit reliable, what is the moat" },
  { stage: "2 · Valuation", period: "2027-04 – 06", read: "Letters up to the latest; Poor Charlie's Almanack", practice: "First buy-side breakdown and ten-year scenarios" },
  { stage: "3 · Themes", period: "2027-07 – 09", read: "Letters pass two: eight theme cards; annual meeting Q&A", practice: "Two more thesis cards; a one-page circle of competence" },
  { stage: "4 · Review", period: "2027-10 – 12", read: "Pass three: re-read the letters relevant to your cases", practice: "Compare predictions with results; decide on rule changes" },
];
