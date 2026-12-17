// Static interactive demo fallback for GitHub Pages when no backend is running.

const DEMO_BUSINESS = {
  id: 1,
  name: 'Sweet Corner Bakery & Boutique',
  category: 'Bakery & Custom Celebrations',
  location: 'Kothapet, Hyderabad',
  audience: 'Families, brides, and young professionals',
  products: 'Birthday Cakes, Artisanal Cookies, Festive Hampers',
  price_range: 'Rs 450 - Rs 2,500',
  goal: 'Increase weekend walk-ins and Instagram orders',
  brand_tone: 'Warm, celebratory, and craft-focused',
};

let demoProducts = [
  {
    id: 1,
    business_id: 1,
    name: 'Birthday Cakes',
    category: 'Custom Cakes',
    description: 'Custom themed birthday cakes with same-day and 24-hour delivery.',
    target_audience: 'Families and young professionals',
    target_geography: 'Hyderabad',
    active: 1,
  },
  {
    id: 2,
    business_id: 1,
    name: 'Artisanal Cookies',
    category: 'Gourmet Cookies',
    description: 'Small-batch butter and Belgian chocolate cookies.',
    target_audience: 'Office teams and gifting shoppers',
    target_geography: 'Hyderabad',
    active: 0,
  },
];

const DEMO_POSTS = [
  { id: 1, business_id: 1, product_id: 1, post_type: 'reel', topic: '48-hour custom cake transformation', likes: 640, comments: 72, engagement: 712, date: '2026-12-12' },
  { id: 2, business_id: 1, product_id: 1, post_type: 'reel', topic: 'Affordable celebration cakes starting at Rs 499', likes: 590, comments: 64, engagement: 654, date: '2026-12-10' },
  { id: 3, business_id: 1, product_id: 1, post_type: 'carousel', topic: 'Top 5 kids birthday cake themes', likes: 380, comments: 41, engagement: 421, date: '2026-12-08' },
  { id: 4, business_id: 1, product_id: 1, post_type: 'story', topic: 'Behind the scenes: frosting & piping', likes: 210, comments: 19, engagement: 229, date: '2026-12-06' },
  { id: 5, business_id: 1, product_id: 1, post_type: 'image', topic: 'Weekend counter showcase', likes: 165, comments: 14, engagement: 179, date: '2026-12-04' },
  { id: 6, business_id: 1, product_id: 2, post_type: 'reel', topic: 'Warm chocolate chip cookie pull', likes: 520, comments: 58, engagement: 578, date: '2026-12-11' },
  { id: 7, business_id: 1, product_id: 2, post_type: 'carousel', topic: 'Festive cookie gift box guide', likes: 340, comments: 28, engagement: 368, date: '2026-12-07' },
];

let demoCompetitors = [
  {
    id: 1,
    business_id: 1,
    product_id: 1,
    name: 'Bakingo Kukatpally',
    location: 'Kukatpally, Hyderabad',
    price_range: 'Rs 549 - Rs 2,200',
    posting_frequency: '4 posts/week',
    content_types: 'Reels, product photos',
    topics: 'Custom cakes, same-day delivery',
    engagement_trend: 'steady',
    source_url: 'https://www.bakingo.com/',
  },
  {
    id: 2,
    business_id: 1,
    product_id: 1,
    name: 'Concu Jubilee Hills',
    location: 'Jubilee Hills, Hyderabad',
    price_range: 'Rs 800 - Rs 3,200',
    posting_frequency: '5 posts/week',
    content_types: 'Reels, carousels',
    topics: 'Artisanal patisserie, gifting',
    engagement_trend: 'growing',
    source_url: 'https://concu.in/',
  },
  {
    id: 3,
    business_id: 1,
    product_id: 2,
    name: 'Subko Craft Bakehouse',
    location: 'Hyderabad',
    price_range: 'Rs 450 - Rs 1,400',
    posting_frequency: '3 posts/week',
    content_types: 'Reels, stories',
    topics: 'Small-batch cookies, coffee',
    engagement_trend: 'growing',
    source_url: 'https://www.subko.coffee/',
  },
];

const DEMO_TRENDS = [
  {
    id: 1,
    title: 'Short-form cake transformation reels',
    topic: '48-hour custom cake transformation',
    what_it_is: 'Behind-the-scenes decorating timelapses outperform static photos by 3.2x.',
    suggested_action: 'Post 2 decorating timelapse reels per week with price range in caption.',
    source: 'MarketMind Demo Insights',
    observation_date: '2026-12-12',
    value: 84,
  },
  {
    id: 2,
    title: 'Bento & mini celebration cakes',
    topic: 'Mini bento cakes under Rs 599',
    what_it_is: 'Growing demand among college students and small gatherings.',
    suggested_action: 'Feature a Rs 499-599 bento cake carousel for weekend orders.',
    source: 'MarketMind Demo Insights',
    observation_date: '2026-12-08',
    value: 76,
  },
  {
    id: 3,
    title: 'Corporate festive cookie hampers',
    topic: 'Artisanal cookie gift boxes',
    what_it_is: 'High search interest for curated local gift boxes.',
    suggested_action: 'Launch a 6-pack tasting box CTA for local offices.',
    source: 'MarketMind Demo Insights',
    observation_date: '2026-12-04',
    value: 68,
  },
];

function computeAnalysis(productId) {
  const posts = productId ? DEMO_POSTS.filter((p) => p.product_id === productId) : DEMO_POSTS;
  const count = posts.length;
  const avg = count ? Math.round((posts.reduce((s, p) => s + p.engagement, 0) / count) * 100) / 100 : 0;
  const byTypeMap = {};
  const byTopicMap = {};
  for (const p of posts) {
    byTypeMap[p.post_type] = byTypeMap[p.post_type] || [];
    byTypeMap[p.post_type].push(p.engagement);
    byTopicMap[p.topic] = byTopicMap[p.topic] || [];
    byTopicMap[p.topic].push(p.engagement);
  }
  const by_post_type = Object.entries(byTypeMap)
    .map(([name, vals]) => ({
      name,
      average_engagement: Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 100) / 100,
      post_count: vals.length,
    }))
    .sort((a, b) => b.average_engagement - a.average_engagement);
  const by_topic = Object.entries(byTopicMap)
    .map(([name, vals]) => ({
      name,
      average_engagement: Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 100) / 100,
      post_count: vals.length,
    }))
    .sort((a, b) => b.average_engagement - a.average_engagement);
  const sorted = [...posts].sort((a, b) => b.engagement - a.engagement);
  const ordered = [...posts].sort((a, b) => (a.date || '').localeCompare(b.date || '') || a.id - b.id);
  const time_series = ordered.map((p) => ({
    id: p.id,
    date: p.date,
    label: (p.date || '').slice(-5) || p.post_type,
    post_type: p.post_type,
    topic: p.topic,
    likes: p.likes,
    comments: p.comments,
    shares: p.shares ?? null,
    reach: p.reach ?? null,
    impressions: p.impressions ?? null,
    engagement: p.engagement,
    engagement_rate: null,
  }));
  const insights = by_post_type.length
    ? [
        {
          id: 'format-leader',
          title: `${by_post_type[0].name} is your highest-performing format`,
          explanation: `Across ${count} logged post(s), ${by_post_type[0].name} posts averaged ${by_post_type[0].average_engagement} engagements vs ${avg} overall.`,
          evidence: { top_value: by_post_type[0].average_engagement, overall_average: avg, sample_size: by_post_type[0].post_count },
          chart_type: 'bar',
          chart_data: by_post_type.slice(0, 5).map((item) => ({ name: item.name, value: item.average_engagement })),
          recommended_action: `Prioritize ${by_post_type[0].name} posts for your next 2 product promotions.`,
        },
        ...(by_topic.length
          ? [
              {
                id: 'topic-leader',
                title: `Top-performing topic: ${by_topic[0].name}`,
                explanation: `Posts about '${by_topic[0].name}' averaged ${by_topic[0].average_engagement} engagements across ${by_topic[0].post_count} post(s).`,
                evidence: { top_value: by_topic[0].average_engagement, sample_size: by_topic[0].post_count },
                chart_type: 'bar',
                chart_data: by_topic.slice(0, 5).map((item) => ({ name: item.name.slice(0, 18), value: item.average_engagement })),
                recommended_action: `Create a follow-up variation around '${by_topic[0].name}'.`,
              },
            ]
          : []),
      ]
    : [];
  return {
    product_id: productId || null,
    post_count: count,
    average_engagement: avg,
    by_post_type,
    by_topic,
    best_post: sorted[0] || null,
    worst_post: sorted[sorted.length - 1] || null,
    best_post_type: by_post_type[0] || null,
    best_topic: by_topic[0] || null,
    summary: by_post_type[0]
      ? `${by_post_type[0].name} posts averaged ${by_post_type[0].average_engagement} engagements. Use this format for your next weekend campaign.`
      : 'Add posts to see engagement analysis.',
    time_series,
    metrics_availability: {
      likes: count > 0,
      comments: count > 0,
      shares: posts.some((p) => p.shares != null),
      reach: posts.some((p) => p.reach > 0),
      impressions: posts.some((p) => p.impressions > 0),
      engagement_rate: false,
    },
    insights,
    ai_report: '',
    ai_generated: false,
  };
}

export async function demoRequest(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const [pathname, qs = ''] = path.split('?');
  const params = new URLSearchParams(qs);
  const productId = Number(params.get('product_id')) || undefined;
  let body = {};
  if (typeof options.body === 'string' && options.body.startsWith('{')) {
    try {
      body = JSON.parse(options.body);
    } catch {
      body = {};
    }
  }

  if (pathname === '/business/1') return { ...DEMO_BUSINESS };
  if (pathname === '/business/1/products' && method === 'GET') return [...demoProducts];
  if (pathname === '/business/1/products' && method === 'POST') {
    const created = { id: Date.now(), business_id: 1, active: 0, ...body };
    demoProducts = [...demoProducts, created];
    return created;
  }
  if (pathname.endsWith('/activate') && method === 'POST') {
    const id = Number(pathname.split('/')[4]);
    demoProducts = demoProducts.map((p) => ({ ...p, active: p.id === id ? 1 : 0 }));
    return demoProducts.find((p) => p.id === id) || demoProducts[0];
  }
  if (pathname === '/posts' && method === 'GET') {
    return productId ? DEMO_POSTS.filter((p) => p.product_id === productId) : [...DEMO_POSTS];
  }
  if (pathname === '/analyze' && method === 'POST') {
    return computeAnalysis(body.product_id);
  }
  if (pathname === '/generate-post' && method === 'POST') {
    const prod = demoProducts.find((p) => p.id === body.product_id) || demoProducts[0];
    return {
      post_type: body.post_type || 'reel',
      topic: body.topic || 'weekend offer',
      caption: `Fresh ${prod.name} crafted for your weekend celebrations in ${DEMO_BUSINESS.location}! Order 24 hours ahead for custom themes.`,
      cta: 'DM us or visit our Kothapet counter today.',
      hashtags: ['#HyderabadBakery', '#CustomCakes', '#WeekendTreat'],
    };
  }
  if (pathname === '/check-post' && method === 'POST') {
    return {
      score: 84,
      verdict: 'Strong',
      feedback: 'Clear local call to action and product focus. Consider adding a short behind-the-scenes reel.',
    };
  }
  if (pathname === '/trends' && method === 'POST') {
    return { trends: DEMO_TRENDS };
  }
  if (pathname === '/trends/intelligence' && method === 'POST') {
    return {
      seed_topic: body.seed_topic || 'Custom Cakes',
      geography_scope: 'India-level (IN)',
      time_series: [],
      related_topics_breakdown: [],
      related_queries: [],
      regional_interest: [],
      youtube: { most_viewed: [], recent_relevant: [] },
      provider_statuses: [{ provider: 'serpapi', available: false }, { provider: 'youtube', available: false }],
    };
  }
  if (pathname === '/trends/live' && method === 'POST') {
    return {
      configured: true,
      provider: 'tavily',
      keywords: ['Custom Cakes', 'Hyderabad'],
      geo: 'Hyderabad',
      date_range: '30d',
      timeline: [],
      averages: [],
      rising_queries: [],
      trending_now: [],
      search_mentions: [
        {
          title: 'Hyderabad Custom Cake & Bakery Demand Outlook',
          url: 'https://www.bakingo.com/',
          content: 'Short-form decorating reels and affordable bento cakes lead weekend local orders.',
          score: 0.91,
          published_date: '2026-12-10',
        },
      ],
      news_items: [],
      metric_note: 'Demo preview mode (connect local backend for live Tavily & Hindsight Cloud calls).',
    };
  }
  if ((pathname === '/competitors' || pathname === '/competitors/discover') && (method === 'GET' || method === 'POST')) {
    const pid = body.product_id || productId;
    const list = pid ? demoCompetitors.filter((c) => c.product_id === pid) : demoCompetitors;
    return pathname === '/competitors/discover' ? { competitors: list } : list;
  }
  if (pathname === '/competitors' && method === 'POST') {
    const item = { id: Date.now(), business_id: 1, ...body };
    demoCompetitors = [item, ...demoCompetitors];
    return item;
  }
  if (pathname.startsWith('/competitors/') && method === 'DELETE') {
    const id = Number(pathname.split('/').pop());
    demoCompetitors = demoCompetitors.filter((c) => c.id !== id);
    return { removed: true };
  }
  if (pathname === '/assistant' && method === 'POST') {
    const prod = demoProducts.find((p) => p.id === body.product_id) || demoProducts[0];
    return {
      answer: `For ${prod.name}, your top-performing format is Reels (avg 683 engagements). Focus this week on a 48-hour transformation reel with a clear Kothapet order CTA. (Preview mode: run the local backend for live LLM + Tavily search.)`,
      research_events: [],
      research_results: [],
      memories_used: [],
    };
  }
  if (pathname === '/ai/config') {
    return { provider: 'demo', model: 'preview-mode', base_url: '', configured: false, api_key_masked: '' };
  }
  if (pathname === '/assistant/performance') {
    return {
      total_requests: 0,
      successful_requests: 0,
      failed_requests: 0,
      avg_duration_ms: 0,
      median_duration_ms: 0,
      p95_duration_ms: 0,
      avg_llm_calls: 0,
      hindsight_operations: { retain: 0, recall: 0, reflect: 0, total: 0 },
      tavily_operations: 0,
      cache_hit_rate: 0,
      recent_requests: [],
    };
  }
  if (pathname === '/trends/providers') {
    return {
      providers: [
        { provider: 'serpapi', label: 'SerpApi (Google Trends)', configured: false, available: false, status: 'not_configured', reason: 'Demo mode' },
        { provider: 'google_trends', label: 'Google Trends (Official API Alpha)', configured: false, available: false, status: 'unavailable', reason: 'Demo mode' },
        { provider: 'youtube', label: 'YouTube Data API v3', configured: false, available: false, status: 'not_configured', reason: 'Demo mode' },
        { provider: 'tavily', label: 'Tavily Web & News Research', configured: false, available: false, status: 'not_configured', reason: 'Demo mode' },
        { provider: 'searchapi', label: 'SearchApi (Optional Google Trends)', configured: false, available: false, status: 'not_configured', reason: 'Demo mode' },
      ],
    };
  }
  if (pathname === '/trends/history') {
    return { items: [] };
  }
  if (pathname === '/memory/activity' || pathname === '/simulator/history') {
    return { items: [], total: 0, limit: 10, offset: 0, has_more: false };
  }
  if (pathname.startsWith('/memory/')) {
    return { items: [], banks: [], connected: false, mode: 'preview' };
  }
  return {};
}
