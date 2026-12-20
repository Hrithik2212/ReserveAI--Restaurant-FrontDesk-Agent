import { ConversationThread, ScenarioKey, StarterOption } from '../types/chat';
import { makeKolkataIso } from '../utils/istTime';

export type ScenarioMeta = {
  key: ScenarioKey;
  title: string;
  shortLabel: string;
  description: string;
  tag: string;
};

export const SCENARIO_META: ScenarioMeta[] = [
  {
    key: 'discover_book',
    title: 'Discover & Book',
    shortLabel: 'Discover & Book',
    description: 'Dietary check, recommendations, date picker & booking confirmation.',
    tag: 'Booking',
  },
  {
    key: 'pre_arrival',
    title: 'Pre-Arrival Reminder',
    shortLabel: 'Pre-Arrival',
    description: 'Jittered heads-up with 15-minute hold window & quick host replies.',
    tag: 'Reminder',
  },
  {
    key: 'post_visit_review',
    title: 'Post-Visit Feedback & Google Review',
    shortLabel: 'Review Funnel',
    description: 'Receipt check-in, order review thought, and shareable Google review card.',
    tag: 'Feedback',
  },
  {
    key: 'abandoned_winback',
    title: 'Abandoned Intent & Win-Back',
    shortLabel: 'Follow-Up & Offer',
    description: 'Contextual next-day follow-up with an Unlimited Pizza / return offer.',
    tag: 'Win-Back',
  },
  {
    key: 'menu_launch',
    title: 'New Menu Launch',
    shortLabel: 'Menu Launch',
    description: 'Seasonal launch screened against guest & companion dietary notes.',
    tag: 'Launch',
  },
  {
    key: 'support_mode',
    title: 'Support Mode & Staff Relay',
    shortLabel: 'Support & Relay',
    description: 'Calm service recovery, zero emojis, no review prompt, live ticket relay.',
    tag: 'Support',
  },
];

export const STARTER_OPTIONS: StarterOption[] = [
  {
    id: 'start-book',
    label: 'Book a table',
    description: 'Pick an outlet, date & time',
    scenarioKey: 'discover_book',
  },
  {
    id: 'start-recs',
    label: 'Looking for recommendations',
    description: 'Wood-fired picks matched to your diet',
    scenarioKey: 'menu_launch',
  },
  {
    id: 'start-offers',
    label: 'Offers & Unlimited Pizza',
    description: 'Tue–Thu ₹699 & return perks',
    scenarioKey: 'abandoned_winback',
  },
  {
    id: 'start-reminder',
    label: 'Upcoming table check-in',
    description: '15-min hold window & running late',
    scenarioKey: 'pre_arrival',
  },
  {
    id: 'start-review',
    label: 'Share visit feedback',
    description: 'Order check-in & Google review card',
    scenarioKey: 'post_visit_review',
  },
  {
    id: 'start-support',
    label: 'Relay a note or get help',
    description: 'Reach the outlet host stand directly',
    scenarioKey: 'support_mode',
  },
];

export const QUICK_CHIP_PROMPTS = [
  { label: 'Need recommendations', scenarioKey: 'menu_launch' as ScenarioKey },
  { label: 'Book a table', scenarioKey: 'discover_book' as ScenarioKey },
  { label: 'Unlimited Pizza ₹699', scenarioKey: 'abandoned_winback' as ScenarioKey },
  { label: 'Running 10 min late', scenarioKey: 'pre_arrival' as ScenarioKey },
  { label: 'Review my last order', scenarioKey: 'post_visit_review' as ScenarioKey },
  { label: 'Issue with my visit', scenarioKey: 'support_mode' as ScenarioKey },
];

export function buildInitialThreads(): ConversationThread[] {
  return [
    {
      id: 'thread-discover-book',
      title: 'Indiranagar · Table for 4',
      subtitle: 'Hold ready — dairy-free picks checked',
      scenarioKey: 'discover_book',
      lastUpdatedAt: makeKolkataIso(0, 12, 46),
      unreadCount: 1,
      badge: 'Active',
      turns: [
        // Older past-visit context for realistic history feel
        {
          id: 'db-t0',
          sender: 'agent',
          mode: 'concierge',
          bubbles: [
            {
              id: 'db-b0-1',
              text: 'Hey Aarav, welcome back to GoodFoods Hearth.',
              createdAt: makeKolkataIso(-2, 19, 12),
            },
            {
              id: 'db-b0-2',
              text: 'Last time you loved the Margherita and Tiramisu at Church Street — just say the word whenever you want another table.',
              createdAt: makeKolkataIso(-2, 19, 12),
            },
          ],
        },
        {
          id: 'db-t1',
          sender: 'user',
          bubbles: [
            {
              id: 'db-b1-1',
              text: 'Need a table for 4 in Indiranagar around 8 PM. One friend can’t have dairy.',
              createdAt: makeKolkataIso(0, 12, 41),
              receipt: 'read',
            },
          ],
        },
        {
          id: 'db-t2',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-db-1',
            label: 'Checking outlets, dairy notes & oven slots…',
            status: 'done',
            durationLabel: '1.1s',
            steps: [
              {
                tool: 'recall_memory',
                note: 'Loaded Aarav’s preference (quiet corner, Indiranagar / Church Street) and noted friend’s dairy restriction.',
              },
              {
                tool: 'search_restaurants',
                note: 'Found Indiranagar (80 Ft Road) with 4-top slots open between 7:30 PM and 8:30 PM.',
              },
              {
                tool: 'dietary_guardrail_check',
                note: 'Screened Vegan Margherita (SAFE p=0.97), Vegan Red Cotta (SAFE p=0.96, cashew nuts noted), Marinara (NEEDS_STAFF_CHECK — Parmesan), Garlic Bread (NEEDS_STAFF_CHECK — butter brush).',
              },
            ],
          },
          bubbles: [
            {
              id: 'db-b2-1',
              text: 'Got you. Indiranagar (80 Ft Road) has a quiet 4-top near the back open tonight around 8 PM.',
              createdAt: makeKolkataIso(0, 12, 42),
            },
            {
              id: 'db-b2-2',
              text: 'For your friend, Vegan Margherita and our cashew-cheese Vegan Red Cotta clear dairy checks. I’ll ask the kitchen to confirm Marinara (has Parmesan by default) and the garlic bread brush before seating.',
              createdAt: makeKolkataIso(0, 12, 42),
              card: {
                type: 'dish_carousel',
                heading: 'Checked for dairy-free dining',
                items: [
                  {
                    id: 'd-marinara',
                    name: 'Marinara',
                    price: '₹280',
                    badge: 'STAFF CHECK',
                    image: '/assets/brikoven/dishes/pizza-marinara.jpg',
                    blurb: 'No mozzarella, but topped with Parmesan — ask kitchen to omit.',
                  },
                  {
                    id: 'd-v-red-cotta',
                    name: 'Vegan Red Cotta',
                    price: '₹420',
                    badge: 'SAFE',
                    image: '/assets/brikoven/dishes/vegan-pizza-red-cotta.jpg',
                    blurb: 'Cashew mozzarella, roasted peppers, fresh basil.',
                  },
                  {
                    id: 'd-v-margh',
                    name: 'Vegan Margherita',
                    price: '₹365',
                    badge: 'SAFE',
                    image: '/assets/brikoven/dishes/vegan-pizza-margherita.jpg',
                    blurb: '72-hr sourdough, house tomato sauce & plant-based cheese.',
                  },
                  {
                    id: 'd-gb',
                    name: 'Stuffed Garlic Bread',
                    price: '₹350',
                    badge: 'STAFF CHECK',
                    image: '/assets/brikoven/dishes/pizza-margherita.jpg',
                    blurb: 'Ask host stand for oil-only brush confirmation.',
                  },
                ],
              },
            },
            {
              id: 'db-b2-3',
              text: 'Which date should I look at for the 4-top?',
              createdAt: makeKolkataIso(0, 12, 42),
              card: {
                type: 'date_mcq',
                title: 'Pick a date',
                subtitle: 'Indiranagar · 4 guests · 8:00 PM',
              },
            },
          ],
        },
        {
          id: 'db-t3',
          sender: 'user',
          bubbles: [
            {
              id: 'db-b3-1',
              text: 'Today works, 8:00 PM under Aarav.',
              createdAt: makeKolkataIso(0, 12, 44),
              receipt: 'read',
            },
          ],
        },
        {
          id: 'db-t4',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-db-2',
            label: 'Holding table & preparing confirmation…',
            status: 'done',
            durationLabel: '0.8s',
            steps: [
              {
                tool: 'hold_table',
                note: 'Placed a 5-minute atomic hold on Table T-07 (4 seats, indoor quiet zone) at Indiranagar.',
              },
              {
                tool: 'relay_staff_note',
                note: 'Drafted kitchen note: “1 guest dairy-free; confirm garlic bread prep & Vegan Red Cotta.”',
              },
            ],
          },
          bubbles: [
            {
              id: 'db-b4-1',
              text: 'I’ve placed a 5-minute hold on a quiet 4-top at Indiranagar.',
              createdAt: makeKolkataIso(0, 12, 45),
              card: {
                type: 'attachment_doc',
                badge: 'HOLD',
                title: 'Reservation summary',
                subtitle: 'GoodFoods Hearth · Indiranagar',
                previewHeader: 'GoodFoods Hearth — Indiranagar (80 Ft Road)',
                previewSubheader: 'Table T-07 · Quiet indoor corner · Party of 4 · 8:00 PM',
                metaLines: [
                  'Guest: Aarav · 15-min grace window till 8:15 PM',
                  'Kitchen note: 1 dairy-free guest (verify bread brush)',
                ],
              },
            },
            {
              id: 'db-b4-2',
              createdAt: makeKolkataIso(0, 12, 45),
              card: {
                type: 'confirm_mcq',
                title: 'Shall I go ahead with the booking?',
                subtitle: 'We’ll keep the table warm till 8:15 PM once confirmed.',
                details: [
                  { label: 'Outlet', value: 'Indiranagar, 80 Ft Rd' },
                  { label: 'Time', value: 'Today · 8:00 PM' },
                  { label: 'Party', value: '4 guests' },
                  { label: 'Dietary note', value: '1 dairy-free' },
                ],
                yesLabel: 'Yes, confirm booking',
                noLabel: 'No, change details',
              },
            },
          ],
        },
        {
          id: 'db-t5',
          sender: 'user',
          bubbles: [
            {
              id: 'db-b5-1',
              text: 'Yes, go ahead!',
              createdAt: makeKolkataIso(0, 12, 46),
              receipt: 'read',
              tapback: '❤️',
            },
          ],
        },
        {
          id: 'db-t6',
          sender: 'agent',
          mode: 'concierge',
          bubbles: [
            {
              id: 'db-b6-1',
              text: 'Locked in! See you and the crew at 8:00 PM.',
              createdAt: makeKolkataIso(0, 12, 46),
              card: {
                type: 'booking_pass',
                code: 'GFH-IND-4821',
                outlet: 'GoodFoods Hearth — Indiranagar',
                address: '872/A, HAL 2nd Stage, 80 Ft Road, Bengaluru 560038',
                dateLabel: 'Today',
                timeLabel: '8:00 PM',
                partySize: 4,
                holdWindow: 'Held till 8:15 PM',
                dietaryNote: '1 dairy-free guest flagged for kitchen',
                status: 'CONFIRMED',
              },
            },
            {
              id: 'db-b6-2',
              text: 'I’ll send a quick heads-up an hour before — just reply here if you’re running late or want to swap seats.',
              createdAt: makeKolkataIso(0, 12, 46),
            },
          ],
        },
      ],
    },
    {
      id: 'thread-pre-arrival',
      title: 'Pre-Arrival · Church Street',
      subtitle: 'Heads-up for your 12:00 PM table',
      scenarioKey: 'pre_arrival',
      lastUpdatedAt: makeKolkataIso(0, 11, 53),
      turns: [
        {
          id: 'pa-t1',
          sender: 'user',
          bubbles: [
            {
              id: 'pa-b1-1',
              text: 'Awesome, booked for 12 noon at Church Street tomorrow.',
              createdAt: makeKolkataIso(-1, 21, 18),
              receipt: 'read',
              tapback: '👍',
            },
          ],
        },
        {
          id: 'pa-t2',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-pa-1',
            label: 'Checking table status & hold window…',
            status: 'done',
            durationLabel: '0.4s',
            steps: [
              {
                tool: 'scheduled_event',
                note: 'Pre-arrival nudge queued for 11:00 AM, tight heads-up jittered to 11:53 AM.',
              },
              {
                tool: 'get_restaurant_details',
                note: 'Church Street flagship (#19, Church St) · 15-minute hold policy till 12:15 PM.',
              },
            ],
          },
          bubbles: [
            {
              id: 'pa-b2-1',
              text: 'Hey Aarav! Quick heads-up for your 12:00 PM table at GoodFoods Hearth Church Street (for 2).',
              createdAt: makeKolkataIso(0, 11, 53),
            },
            {
              id: 'pa-b2-2',
              text: 'We’ll hold it till 12:15 PM. Reply here if you’re running a few minutes late or want us to flag anything for the kitchen.',
              createdAt: makeKolkataIso(0, 11, 53),
              card: {
                type: 'choice_mcq',
                title: 'How’s your ETA looking?',
                options: [
                  { id: 'on-time', label: 'On my way, reaching by 12:00', hint: 'No change needed' },
                  { id: 'late-10', label: 'Running 10 minutes late', hint: 'Alerts host stand right away' },
                  { id: 'modify', label: 'Push back by 30 minutes', hint: 'Checks next open slot' },
                ],
              },
            },
          ],
        },
      ],
    },
    {
      id: 'thread-post-visit',
      title: 'Receipt Check-In · Church Street',
      subtitle: 'How was The Anna & Tiramisu?',
      scenarioKey: 'post_visit_review',
      lastUpdatedAt: makeKolkataIso(0, 16, 22),
      badge: 'Review',
      turns: [
        {
          id: 'pv-t0',
          sender: 'agent',
          mode: 'concierge',
          bubbles: [
            {
              id: 'pv-b0-1',
              text: 'Hope you enjoyed lunch today!',
              createdAt: makeKolkataIso(0, 16, 18),
              card: {
                type: 'attachment_doc',
                badge: 'BILL',
                title: 'Order receipt',
                subtitle: 'GoodFoods Hearth · Church Street · ₹1,310',
                previewHeader: 'Receipt #CS-9914 · Seated Table 04',
                previewSubheader: '1× The Anna · 1× Marinara · 1× Garlic Bread · 1× Classic Tiramisu',
                metaLines: ['Paid 12:48 PM · +65 Embers earned'],
              },
            },
          ],
        },
        {
          id: 'pv-t1',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-pv-1',
            label: 'Reviewing your order…',
            status: 'done',
            durationLabel: '0.9s',
            steps: [
              {
                tool: 'recall_memory',
                note: 'Matched receipt items against Aarav’s previous favorites (Classic Tiramisu).',
              },
              {
                tool: 'check_support_tickets',
                note: 'No open complaints or staff escalations tied to this visit.',
              },
            ],
          },
          bubbles: [
            {
              id: 'pv-b1-1',
              text: 'Especially that Anna Pizza and the Tiramisu — how did everything come out today?',
              createdAt: makeKolkataIso(0, 16, 19),
            },
          ],
        },
        {
          id: 'pv-t2',
          sender: 'user',
          bubbles: [
            {
              id: 'pv-b2-1',
              text: 'Crust on The Anna was killer and the Tiramisu was honestly the best part. Super quick service too.',
              createdAt: makeKolkataIso(0, 16, 21),
              receipt: 'read',
              tapback: '❤️',
            },
          ],
        },
        {
          id: 'pv-t3',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-pv-2',
            label: 'Reviewing your order & drafting review link…',
            status: 'done',
            durationLabel: '0.7s',
            steps: [
              {
                tool: 'record_feedback',
                note: 'Logged positive sentiment (5/5) linked to Receipt #CS-9914.',
              },
              {
                tool: 'generate_review_link',
                note: 'Prepared Google Maps review link + copyable draft in Aarav’s own words.',
              },
            ],
          },
          bubbles: [
            {
              id: 'pv-b3-1',
              text: 'Made our kitchen team’s day! Glad The Anna and Tiramisu hit the spot.',
              createdAt: makeKolkataIso(0, 16, 22),
            },
            {
              id: 'pv-b3-2',
              text: 'If you have 10 seconds, dropping a quick review really helps the Church Street crew. I drafted a line from what you said — tweak or copy as-is.',
              createdAt: makeKolkataIso(0, 16, 22),
              card: {
                type: 'google_review',
                outlet: 'GoodFoods Hearth — Church Street',
                ratingPreview: 5,
                draftSnippet:
                  'Stopped by GoodFoods Hearth Church Street for lunch — the sourdough crust on The Anna was spot on, service was super quick, and the Classic Tiramisu stole the show.',
                ctaLabel: 'Share Google review',
                mapsUrl: 'https://search.google.com/local/writereview?placeid=CHURCH_STREET_GFH',
              },
            },
          ],
        },
      ],
    },
    {
      id: 'thread-abandoned',
      title: 'Whitefield · Unlimited Pizza',
      subtitle: 'Quick follow-up + perk unlocked',
      scenarioKey: 'abandoned_winback',
      lastUpdatedAt: makeKolkataIso(0, 10, 35),
      turns: [
        {
          id: 'aw-t1',
          sender: 'user',
          bubbles: [
            {
              id: 'aw-b1-1',
              text: 'Does Whitefield still do the Unlimited Pizza afternoon thing?',
              createdAt: makeKolkataIso(-1, 16, 8),
              receipt: 'read',
            },
          ],
        },
        {
          id: 'aw-t2',
          sender: 'agent',
          mode: 'concierge',
          bubbles: [
            {
              id: 'aw-b2-1',
              text: 'Yep! Whitefield is one of our 6 Unlimited Pizza outlets — Tue to Thu, 12:00 PM to 6:00 PM, ₹699 + GST.',
              createdAt: makeKolkataIso(-1, 16, 9),
            },
            {
              id: 'aw-b2-2',
              text: 'Want me to check a table for this week?',
              createdAt: makeKolkataIso(-1, 16, 9),
            },
          ],
        },
        {
          id: 'aw-t3',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-aw-1',
            label: 'Checking open lunch slots & loyalty perks…',
            status: 'done',
            durationLabel: '0.8s',
            steps: [
              {
                tool: 'check_availability',
                note: 'Whitefield has 12:30 PM and 1:30 PM slots open for Tue–Thu Unlimited Pizza.',
              },
              {
                tool: 'issue_offer',
                note: 'Generated single-use complimentary Garlic Bread perk valid through Sunday.',
              },
            ],
          },
          bubbles: [
            {
              id: 'aw-b3-1',
              text: 'Still thinking about Whitefield for lunch? A couple of 12:30 PM slots are still open.',
              createdAt: makeKolkataIso(0, 10, 35),
            },
            {
              id: 'aw-b3-2',
              text: 'Also unlocked a small return perk since it’s been a few weeks since your last visit.',
              createdAt: makeKolkataIso(0, 10, 35),
              card: {
                type: 'offer_card',
                tag: 'EMBERS CIRCLE PERK',
                title: 'Unlimited Pizza + Garlic Bread on us',
                description:
                  '₹699 + 5% GST · Tue–Thu, 12:00 PM – 6:00 PM at Whitefield, Bellandur, Sarjapur, Palace Road, AECS & Vidyaranyapura.',
                validity: 'Valid till Sunday',
                code: 'EMBER-GB24',
              },
            },
            {
              id: 'aw-b3-3',
              createdAt: makeKolkataIso(0, 10, 35),
              card: {
                type: 'date_mcq',
                title: 'Want me to grab a lunch table?',
                subtitle: 'Whitefield (EPIP Zone) · 12:30 PM',
              },
            },
          ],
        },
      ],
    },
    {
      id: 'thread-menu-launch',
      title: 'New Menu Drop · Sourdough',
      subtitle: 'Screened for your preferences',
      scenarioKey: 'menu_launch',
      lastUpdatedAt: makeKolkataIso(0, 11, 12),
      turns: [
        {
          id: 'ml-t1',
          sender: 'agent',
          mode: 'concierge',
          thought: {
            id: 'th-ml-1',
            label: 'Evaluating dietary safety for you & friends…',
            status: 'done',
            durationLabel: '1.3s',
            steps: [
              {
                tool: 'dietary_guardrail_check',
                note: 'Checked full ingredient & kitchen prep notes for this week’s seasonal drop.',
              },
              {
                tool: 'dietary_guardrail_check',
                note: 'Smokey Marzano & Vegan Margherita marked SAFE; Stracciatello flagged for staff check when dining with dairy-free friends.',
              },
            ],
          },
          bubbles: [
            {
              id: 'ml-b1-1',
              text: 'Fresh out of the deck oven this week — a few picks we matched against what you and your crew usually order.',
              createdAt: makeKolkataIso(0, 11, 11),
            },
            {
              id: 'ml-b1-2',
              text: 'Two safe favorites if your dairy-free friend joins, plus one fresh burrata special just for you.',
              createdAt: makeKolkataIso(0, 11, 12),
              card: {
                type: 'dish_carousel',
                heading: 'This week’s oven picks',
                items: [
                  {
                    id: 'ml-smokey',
                    name: 'Smokey Marzano',
                    price: '₹420',
                    badge: 'NEW',
                    image: '/assets/brikoven/dishes/pizza-smokey-marzano.jpg',
                    blurb: 'Charred tomato base, blistered crust, house basil oil.',
                  },
                  {
                    id: 'ml-v-margh',
                    name: 'Vegan Margherita',
                    price: '₹365',
                    badge: 'SAFE',
                    image: '/assets/brikoven/dishes/vegan-pizza-margherita.jpg',
                    blurb: 'Plant-based cashew mozzarella, zero dairy.',
                  },
                  {
                    id: 'ml-stracc',
                    name: 'Stracciatello',
                    price: '₹420',
                    badge: 'STAFF CHECK',
                    image: '/assets/brikoven/dishes/pizza-stracciatello.jpg',
                    blurb: 'Fresh daily curd cheese — skip when dining dairy-free.',
                  },
                  {
                    id: 'ml-tiramisu',
                    name: 'Classic Tiramisu',
                    price: '₹420',
                    badge: 'NEW',
                    image: '/assets/brikoven/dishes/dessert-classic-tiramisu.jpg',
                    blurb: 'Mascarpone & espresso soak — made fresh every morning.',
                  },
                ],
              },
            },
            {
              id: 'ml-b1-3',
              createdAt: makeKolkataIso(0, 11, 12),
              card: {
                type: 'choice_mcq',
                title: 'Want to try these this week?',
                options: [
                  { id: 'save-fri', label: 'Hold a table for Friday evening', hint: 'Indiranagar or Church Street' },
                  { id: 'show-vegan', label: 'Show only dairy-free options', hint: 'Filter for the whole group' },
                  { id: 'later', label: 'Remind me next weekend', hint: 'No spam till then' },
                ],
              },
            },
          ],
        },
      ],
    },
    {
      id: 'thread-support',
      title: 'Support · Order Delay Follow-Up',
      subtitle: 'Ticket escalated to outlet manager',
      scenarioKey: 'support_mode',
      lastUpdatedAt: makeKolkataIso(0, 13, 2),
      badge: 'Support',
      turns: [
        {
          id: 'sp-t1',
          sender: 'user',
          bubbles: [
            {
              id: 'sp-b1-1',
              text: 'Hey, honestly disappointed tonight. Our pizza arrived lukewarm after waiting 25 minutes past the slot at Koramangala.',
              createdAt: makeKolkataIso(0, 13, 0),
              receipt: 'read',
            },
          ],
        },
        {
          id: 'sp-t2',
          sender: 'agent',
          mode: 'support',
          thought: {
            id: 'th-sp-1',
            label: 'Switching to Support Mode & notifying Koramangala lead…',
            status: 'done',
            durationLabel: '0.6s',
            steps: [
              {
                tool: 'record_feedback',
                note: 'Logged negative sentiment (2/5). Suppressed review prompt and set tone to calm / zero emojis.',
              },
              {
                tool: 'create_support_ticket',
                note: 'Created ticket #TK-2049 (severity: high, wait-time & temperature issue).',
              },
              {
                tool: 'relay_staff_note',
                note: 'Alerted Koramangala host stand & shift manager with full context summary.',
              },
            ],
          },
          bubbles: [
            {
              id: 'sp-b2-1',
              text: 'I’m really sorry about that wait and that the pizza wasn’t hot when it reached your table. That’s not the experience we want you having at Koramangala.',
              createdAt: makeKolkataIso(0, 13, 1),
            },
            {
              id: 'sp-b2-2',
              text: 'I’ve flagged this directly with the shift manager — no need to repeat anything, they have your full note and will reach out shortly.',
              createdAt: makeKolkataIso(0, 13, 2),
              card: {
                type: 'support_ticket',
                ticketId: 'TK-2049',
                outlet: 'GoodFoods Hearth — Koramangala',
                status: 'Escalated to shift manager',
                slaText: 'Callback / reply within 10 mins',
                summary: '25-min wait past slot and lukewarm pizza served at table. Review prompt withheld.',
              },
            },
            {
              id: 'sp-b2-3',
              createdAt: makeKolkataIso(0, 13, 2),
              card: {
                type: 'choice_mcq',
                title: 'How would you like the manager to follow up?',
                options: [
                  { id: 'call-now', label: 'Request a quick call on this number', hint: 'Within 10 minutes' },
                  { id: 'chat-here', label: 'Keep it right here on chat', hint: 'Shift manager joins this thread' },
                  { id: 'table-visit', label: 'Send someone to our table now', hint: 'Immediate host-stand relay' },
                ],
              },
            },
          ],
        },
      ],
    },
    {
      id: 'thread-past-1',
      title: 'Palace Road · Brunch Inquiry',
      subtitle: 'Closed · 5 guests seated',
      scenarioKey: 'past_history',
      lastUpdatedAt: makeKolkataIso(-5, 11, 20),
      turns: [
        {
          id: 'ph-t1',
          sender: 'user',
          bubbles: [
            {
              id: 'ph-b1-1',
              text: 'Hey do you have breakfast sourdough toasties at Palace Road on Sunday?',
              createdAt: makeKolkataIso(-5, 11, 14),
              receipt: 'read',
            },
          ],
        },
        {
          id: 'ph-t2',
          sender: 'agent',
          mode: 'concierge',
          bubbles: [
            {
              id: 'ph-b2-1',
              text: 'Yes! Palace Road opens at 8:00 AM with the full breakfast menu — Burrata Toastie, Wild Mushroom, and bagels.',
              createdAt: makeKolkataIso(-5, 11, 15),
            },
            {
              id: 'ph-b2-2',
              text: 'Saved a 5-top for you last Sunday — hope brunch was great!',
              createdAt: makeKolkataIso(-5, 11, 20),
              card: {
                type: 'booking_pass',
                code: 'BO-PAL-3310',
                outlet: 'GoodFoods Hearth — Palace Road',
                address: 'Prestige Trade Towers, Palace Rd, Bengaluru 560001',
                dateLabel: 'Last Sunday',
                timeLabel: '10:30 AM',
                partySize: 5,
                holdWindow: 'Completed',
                status: 'CONFIRMED',
              },
            },
          ],
        },
      ],
    },
  ];
}
