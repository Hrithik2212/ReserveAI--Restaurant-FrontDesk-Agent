export type Sender = 'agent' | 'user' | 'system';

export type ThoughtStep = {
  tool: string;
  note: string;
};

export type ThoughtTrace = {
  id: string;
  label: string;
  status: 'thinking' | 'done';
  durationLabel?: string;
  steps: ThoughtStep[];
};

export type DateMcqCardData = {
  type: 'date_mcq';
  title: string;
  subtitle?: string;
  selected?: 'today' | 'tomorrow' | 'calendar';
  pickedDateIso?: string;
};

export type ConfirmMcqCardData = {
  type: 'confirm_mcq';
  title: string;
  subtitle?: string;
  details?: { label: string; value: string }[];
  yesLabel: string;
  noLabel: string;
  choice?: 'yes' | 'no';
};

export type ChoiceOption = {
  id: string;
  label: string;
  hint?: string;
};

export type ChoiceMcqCardData = {
  type: 'choice_mcq';
  title: string;
  options: ChoiceOption[];
  selectedId?: string;
};

export type AttachmentDocCardData = {
  type: 'attachment_doc';
  badge: string;
  title: string;
  subtitle: string;
  previewHeader?: string;
  previewSubheader?: string;
  metaLines: string[];
};

export type DishItem = {
  id: string;
  name: string;
  price: string;
  badge: 'SAFE' | 'STAFF CHECK' | 'NEW';
  image: string;
  blurb: string;
};

export type DishCarouselCardData = {
  type: 'dish_carousel';
  heading?: string;
  items: DishItem[];
};

export type BookingPassCardData = {
  type: 'booking_pass';
  code: string;
  outlet: string;
  address: string;
  dateLabel: string;
  timeLabel: string;
  partySize: number;
  holdWindow: string;
  dietaryNote?: string;
  status: 'HELD' | 'CONFIRMED' | 'MODIFIED';
};

export type GoogleReviewCardData = {
  type: 'google_review';
  outlet: string;
  ratingPreview: number;
  draftSnippet: string;
  ctaLabel: string;
  mapsUrl: string;
};

export type OfferCardData = {
  type: 'offer_card';
  tag: string;
  title: string;
  description: string;
  validity: string;
  code: string;
};

export type SupportTicketCardData = {
  type: 'support_ticket';
  ticketId: string;
  outlet: string;
  status: string;
  slaText: string;
  summary: string;
};

export type InteractiveCard =
  | DateMcqCardData
  | ConfirmMcqCardData
  | ChoiceMcqCardData
  | AttachmentDocCardData
  | DishCarouselCardData
  | BookingPassCardData
  | GoogleReviewCardData
  | OfferCardData
  | SupportTicketCardData;

export type MessageBubble = {
  id: string;
  text?: string;
  createdAt: string; // ISO timestamp (rendered strictly in Asia/Kolkata)
  receipt?: 'sent' | 'delivered' | 'read';
  tapback?: string;
  card?: InteractiveCard;
};

export type ChatTurn = {
  id: string;
  sender: Sender;
  mode?: 'concierge' | 'support';
  modelId?: string;
  provider?: string;
  thought?: ThoughtTrace;
  bubbles: MessageBubble[];
};

export type ScenarioKey =
  | 'discover_book'
  | 'pre_arrival'
  | 'post_visit_review'
  | 'abandoned_winback'
  | 'menu_launch'
  | 'support_mode';

export type ConversationThread = {
  id: string;
  userId?: string;
  title: string;
  subtitle: string;
  scenarioKey: ScenarioKey | 'past_history';
  mode?: 'concierge' | 'support';
  lastUpdatedAt: string;
  unreadCount?: number;
  badge?: string;
  isDemo?: boolean;
  turns: ChatTurn[];
};

export type StarterOption = {
  id: string;
  label: string;
  description: string;
  scenarioKey: ScenarioKey;
};

export type AuthUser = {
  userId: string;
  phone: string;
  name: string;
  embersPoints: number;
  homeCity: string;
  emojiAffinity: number;
};

export type LoginResponse = {
  user?: AuthUser;
  needsName: boolean;
  isNewUser: boolean;
  phone?: string;
};

export type DemoGuestPreset = {
  name: string;
  phone: string;
  note: string;
};

export type ModelOption = {
  provider: string;
  model: string;
  label: string;
};

export type ProviderModelsGroup = {
  provider: string;
  displayName: string;
  defaultModel: string;
  models: ModelOption[];
};

export type ModelsCatalogResponse = {
  defaultProvider: string;
  defaultModel: string;
  providers: ProviderModelsGroup[];
  hasLiveProvider: boolean;
};

export type SendMessageResponse = {
  userMessage: ChatTurn;
  agentTurn: ChatTurn;
  conversation: {
    id: string;
    userId: string;
    title: string;
    subtitle: string;
    mode: 'concierge' | 'support';
    lastUpdatedAt: string;
    isDemo: boolean;
  };
  modelUsed: {
    provider: string;
    model: string;
  };
  route: {
    mode: 'concierge' | 'support';
    source: string;
    reason: string;
    confidence: number;
    allergyOrSafety: boolean;
  };
  policyEvents: {
    kind: string;
    mode: string;
    detail: Record<string, unknown>;
  }[];
};

export type MemoryItem = {
  id: string;
  subject: string;
  category: string;
  content: string;
  confidence: number;
  status: 'active' | 'superseded' | 'expired';
  created_at: string;
};

export type PeerCardSummary = {
  user_id?: string;
  home_city?: string;
  preferred_areas?: string[];
  dietary_summary?: string[];
  companions_diet?: unknown[];
  favorite_dishes?: string[];
  rolling_summary?: string;
  updated_at?: string;
};

export type MemoriesResponse = {
  user_id: string;
  memories: MemoryItem[];
  peer_card: PeerCardSummary;
};
