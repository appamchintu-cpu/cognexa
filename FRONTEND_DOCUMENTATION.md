# MarketMind Frontend Documentation

## Overview
MarketMind is a single-page React application (SPA) for market intelligence and trend analysis. The entire frontend is contained in a single main.jsx file (3,703 lines) with accompanying styles.css.

**Tech Stack:**
- React 18 (hooks-based, no class components)
- Recharts for data visualization
- Lucide React for icons
- Vite as build tool
- No CSS framework (custom CSS)

**File Structure:**
```
frontend/
├── src/
│   ├── main.jsx          (3,703 lines - entire app)
│   ├── styles.css        (1,761 lines - all styles)
│   ├── csv.js            (CSV validation utilities)
│   └── demoFallback.js   (Demo data)
├── index.html
├── package.json
└── vite.config.js
```

---

## Application Architecture

### Main App Component (Root)
Located at bottom of main.jsx. Manages:
- Global state (profile, businesses, products, posts, page navigation)
- API communication with backend at http://127.0.0.1:8000
- Navigation between pages
- Product/business selection

**Key State:**
- `page`: Current active page (dashboard, trends, assistant, etc.)
- `profile`: User profile data
- `businesses`: List of businesses
- `activeProduct`: Currently selected product
- `posts`: Social media posts data
- `analysis`: Analytics data

---

## Pages & Components

### 1. Dashboard (Overview)
**Component:** `Dashboard`
**Route:** page === 'dashboard'

**Features:**
- Greeting message: "Good morning, [name]"
- 4 stat cards:
  - Logged posts count
  - Average engagement
  - Best format
  - Memory status
- Engagement chart (last 8 posts, bar chart)
- Format performance (bar chart showing post types)

**Data Sources:**
- `posts` array
- `analysis` object from /analyze endpoint

**Visual Elements:**
- Bar charts using Recharts (BarChart, XAxis, YAxis, CartesianGrid, Tooltip)
- Stat cards with icons
- Color scheme: Purple primary (#635BFF)

---

### 2. Trends Page
**Component:** `Trends`
**Route:** page === 'trends'

**Purpose:** Google Trends data visualization and market intelligence

**Layout Structure:**
1. **Page Heading**
   - Title: "Search Interest & Market Signals"
   - Time range filters: Last 30 Days | Last 90 Days | Last 12 Months | Last 5 Years
   
2. **Section 1: Search Interest Graph (CAROUSEL)**
   - LineChart showing Google Trends relative interest index (0-100)
   - **NEW FEATURE:** Carousel navigation - shows ONE trend line at a time
   - Previous/Next buttons (ChevronLeft/ChevronRight icons)
   - Current topic name displayed above chart
   - Counter: "X of Y" topics
   - Toggle: Weekly/Monthly granularity
   - Geography: India-level (IN)
   
3. **Section 2A: Trending Topics**
   - List of 20 related topics from SerpApi
   - Each topic shows:
     - Rank number
     - Topic name
     - Classification pill (rising/breakout)
     - Change percentage
   - "View All" toggle to expand/collapse
   - Click topic to search for it
   
4. **Section 2B: Trending Keywords**
   - List of 20 related search queries from SerpApi
   - Same format as topics
   - Click keyword to search for it
   
5. **Section 3: Trending YouTube Videos**
   - Grid of video cards
   - Each card shows:
     - Thumbnail image
     - Video title
     - Channel name
     - View count (formatted: 4.6M, 642.2k)
     - Published date
   - Links open in new tab

**API Endpoint:**
POST /trends/intelligence
```json
{
  "business_id": 1,
  "product_id": null,
  "seed_topic": "embroidery designs",
  "granularity": "weekly",
  "range_days": 30,
  "include_research": true,
  "include_youtube": true
}
```

**Key State:**
- `range`: Time range (30/90/365/1825 days)
- `granularity`: weekly/monthly
- `intel`: Full trend intelligence response
- `loading`: Loading state
- `topicLimit`, `keywordLimit`: Show 10 or all
- `activeSeriesIndex`: Current carousel position (NEW)

**Data Flow:**
1. User selects time range → triggers loadTrends()
2. Backend fetches from SerpApi (or cache if rate-limited)
3. Response contains:
   - `time_series`: Array of {period_start, related_topic, metric_value}
   - `related_topics_breakdown`: 20 topics with classification
   - `related_queries`: 20 keywords
   - `youtube.most_viewed`: Video data
4. Frontend transforms time_series into chart data
5. Carousel navigation allows viewing one topic at a time

**Chart Details:**
- X-axis: Dates (YYYY-MM-DD format)
- Y-axis: 0-100 (Google Trends relative interest index)
- Single line shown at a time (carousel mode)
- Blue line (#635BFF)
- Tooltip shows "Interest index: X / 100"

---

### 3. AI Assistant
**Component:** `Assistant`
**Route:** page === 'assistant'

**Purpose:** Chat interface with AI for market strategy

**Features:**
- Message history with user/assistant bubbles
- Text input with send button
- Streaming responses
- Performance metrics sidebar

**API:** POST /assistant/stream (Server-Sent Events)

---

### 4. Idea Simulator (formerly Customer Mind Simulator)
**Component:** `Simulator`
**Route:** page === 'simulator'

**Purpose:** Test product positioning with hypothetical customer perspectives

**Features:**
- Text area for product idea input
- "Simulate Response" button
- Shows simulated customer feedback
- History of past simulations

---

### 5. Competitors
**Component:** `Intelligence`
**Route:** page === 'intelligence'

**Purpose:** Competitor research and tracking

**Features:**
- Add competitor form (name, website, description)
- Competitor list with cards
- "Research" button to fetch competitor data
- Delete competitor

**API:**
- POST /competitors - Add competitor
- POST /competitors/discover - Research competitor
- GET /competitors - List competitors

---

### 6. Social Analytics
**Component:** `Analytics`
**Route:** page === 'analytics'

**Purpose:** Social media post performance analysis

**Features:**
- Post performance table
- Engagement metrics
- Filter by post type
- Sort by engagement/date

---

### 7. Memory
**Component:** `Memory`
**Route:** page === 'memory'

**Purpose:** View and manage stored insights

**Features:**
- Activity log timeline
- Memory entries with timestamps
- Context/source information

---

### 8. Settings
**Component:** `Settings`
**Route:** page === 'settings'

**Purpose:** App configuration

**Features:**
- Profile editing
- Business/product management
- API key configuration

---

## UI Components

### Reusable Components

**Card**
```jsx
<Card>
  <div className="card-heading">
    <div>
      <span className="kicker">Label</span>
      <h2>Title</h2>
    </div>
  </div>
  {/* content */}
</Card>
```

**Stat**
```jsx
<Stat 
  icon={TrendingUp} 
  label="Average engagement" 
  value="1.2k" 
  detail="Likes + comments" 
/>
```

**Empty State**
```jsx
<Empty text="No data available" />
```

---

## Header Layout

**Left Side:**
- MarketMind logo
- Search bar (trends search)

**Right Side:**
- User avatar with initials (removed: demo data badge, local memory badge, notification bell)

---

## Sidebar Navigation

**Menu Items:**
1. Overview (Home icon)
2. AI Assistant (Sparkles icon)
3. Idea Simulator (Bot icon) - RENAMED from "Customer Mind Simulator"
4. Competitors (Users icon)
5. Trends (TrendingUp icon) - ACTIVE/HIGHLIGHTED
6. Social Analytics (BarChart3 icon)
7. Memory (Database icon)
8. Settings (Settings icon)

**Bottom Card:**
- Business profile card
- "lalitha designers" with location
- "Ask Strategist" button

---

## Color Scheme

**Primary Colors:**
- Purple: #635BFF (primary buttons, highlights)
- Green: #10B981 (success states)
- Orange: #F59E0B (warnings)
- Pink: #EC4899 (accents)
- Blue: #0EA5E9 (links)

**Neutrals:**
- Background: #FFFFFF
- Borders: #E2E8F0
- Text: #1E293B
- Muted text: #64748B
- Light gray: #F8FAFC

**Chart Colors:**
- Series 1: #635BFF (purple)
- Series 2: #10B981 (green)
- Series 3: #F59E0B (orange)
- Series 4: #EC4899 (pink)
- Series 5: #0EA5E9 (blue)

---

## Responsive Behavior

**Breakpoints:**
- Desktop: 1200px+
- Tablet: 768px - 1199px
- Mobile: < 768px

**Mobile Adaptations:**
- Sidebar collapses to hamburger menu
- Charts reduce height
- Two-column layouts stack
- Video grid becomes single column

---

## Recent Changes Made

1. ✅ Removed demo data badge from header
2. ✅ Removed local memory badge from header
3. ✅ Removed notification bell icon from header
4. ✅ Removed "Generate Today's Post" button from Dashboard
5. ✅ Changed "Customer Mind Simulator" to "Idea Simulator"
6. ✅ Fixed trending topics/keywords data loading (hardcoded seed_topic to match cache)
7. ✅ Added carousel navigation to trend graph (one line at a time with prev/next buttons)
8. ✅ Fixed product_id to null to use cached SerpApi data

---

## Known Issues & Constraints

1. **SerpApi Rate Limit:** Free tier = 100 searches/month. Currently rate-limited (HTTP 429). App uses cached data.
2. **Cached Data:** Trending topics/keywords from cache with seed_topic "embroidery designs"
3. **Hardcoded Values:**
   - business_id: 1
   - product_id: null (to use cache)
   - seed_topic: 'embroidery designs' (to match cached data)

---

## Data Flow Summary

```
User Action (Trends Page)
    ↓
loadTrends() triggered
    ↓
POST /trends/intelligence
    ↓
Backend checks SerpApi cache
    ↓
Returns cached response:
  - time_series (chart data)
  - related_topics_breakdown (20 topics)
  - related_queries (20 keywords)
  - youtube videos
    ↓
Frontend transforms data:
  - Groups time_series by date
  - Creates carousel for topics
  - Displays one line at a time
    ↓
User clicks prev/next to navigate topics
```

---

## Component Hierarchy

```
App
├── Header
│   ├── Logo
│   ├── SearchBar
│   └── UserAvatar
├── Sidebar
│   ├── ProductSelector
│   ├── Navigation Menu
│   └── BusinessCard
└── MainContent
    ├── Dashboard
    │   ├── Stats (4 cards)
    │   ├── EngagementChart
    │   └── FormatPerformanceChart
    ├── Trends
    │   ├── TimeRangeFilters
    │   ├── SearchInterestGraph (CAROUSEL)
    │   ├── TrendingTopics
    │   ├── TrendingKeywords
    │   └── YouTubeVideos
    ├── Assistant (Chat UI)
    ├── Simulator (Idea testing)
    ├── Intelligence (Competitors)
    ├── Analytics (Social media)
    ├── Memory (Insights log)
    └── Settings (Config)
```

---

## Utility Functions

**formatCompactNumber(val)**
- Converts numbers to compact format: 1200 → "1.2k", 1500000 → "1.5M"

**formatPercent(val)**
- Formats percentages: 12.5 → "12.5%"

**normalizeTrendSeed(value)**
- Cleans trend search terms
- Removes trailing words: "and", "anc", "the", "for"
- Example: "embroidery designs and c" → "embroidery designs"

**request(url, options)**
- Wrapper for fetch API
- Handles JSON parsing
- Error handling

---

## File Locations

**Main application:** `/home/chintu/projects/marketmind/frontend/src/main.jsx`
**Styles:** `/home/chintu/projects/marketmind/frontend/src/styles.css`
**Backend API:** `http://127.0.0.1:8000`
**Dev server:** `http://localhost:5173`

---

## To Customize the Frontend

**Common requests:**
1. Change colors → Edit color variables in styles.css or inline styles in main.jsx
2. Modify layout → Find component in main.jsx, adjust JSX structure
3. Add/remove sections → Modify component's return JSX
4. Change text → Search for text string, replace inline
5. Adjust chart appearance → Modify Recharts component props (colors, ticks, domains)

**Example: Change primary purple color**
- Find: `#635BFF`
- Replace with new hex color throughout main.jsx and styles.css

**Example: Hide a section**
- Find the Card component wrapping the section
- Comment out or remove the entire Card block

---

## Instructions for Agent

This is a complete map of the MarketMind frontend. The user wants to customize the UI/UX. When they provide new requirements:

1. Identify which page/component needs changes
2. Locate the component in main.jsx (use line numbers from search results)
3. Make targeted edits with patch tool
4. For color changes, search for hex codes
5. For layout changes, modify JSX structure
6. For new features, add state hooks and handlers
7. Test changes by refreshing localhost:5173

The app is currently running and functional. Backend is at port 8000, frontend at port 5173. All changes should maintain the existing data flow and API contracts unless explicitly requested to change them.
