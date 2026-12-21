import {
  ConversationThread,
  DemoGuestPreset,
  LoginResponse,
  MemoriesResponse,
  ModelsCatalogResponse,
  SendMessageResponse,
} from '../types/chat';

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // keep status fallback
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

export async function loginGuest(phone: string, name?: string): Promise<LoginResponse> {
  return apiFetch<LoginResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ phone, name, channel: 'web' }),
  });
}

export async function fetchDemoPresets(): Promise<DemoGuestPreset[]> {
  const data = await apiFetch<{ presets: DemoGuestPreset[] }>('/api/auth/presets');
  return data.presets;
}

export async function fetchModelsCatalog(): Promise<ModelsCatalogResponse> {
  return apiFetch<ModelsCatalogResponse>('/api/models');
}

export async function fetchConversations(userId: string): Promise<ConversationThread[]> {
  const data = await apiFetch<{ conversations: ConversationThread[] }>(
    `/api/conversations?user_id=${encodeURIComponent(userId)}`
  );
  return data.conversations;
}

export async function createLiveConversation(
  userId: string,
  title = 'New conversation'
): Promise<ConversationThread> {
  const data = await apiFetch<{ conversation: ConversationThread }>('/api/conversations', {
    method: 'POST',
    body: JSON.stringify({ user_id: userId, title }),
  });
  return data.conversation;
}

export async function fetchConversationDetail(
  conversationId: string
): Promise<ConversationThread> {
  const data = await apiFetch<{ conversation: ConversationThread }>(
    `/api/conversations/${encodeURIComponent(conversationId)}`
  );
  return data.conversation;
}

export async function sendChatMessage(
  conversationId: string,
  text: string,
  opts?: { provider?: string; model?: string; channel?: 'web' | 'imessage' }
): Promise<SendMessageResponse> {
  return apiFetch<SendMessageResponse>(
    `/api/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: 'POST',
      body: JSON.stringify({
        text,
        channel: opts?.channel ?? 'web',
        provider: opts?.provider,
        model: opts?.model,
      }),
    }
  );
}

export async function fetchMemories(
  userId: string,
  includeInactive = false
): Promise<MemoriesResponse> {
  return apiFetch<MemoriesResponse>(
    `/api/memories?user_id=${encodeURIComponent(userId)}&include_inactive=${includeInactive}`
  );
}

export async function deleteMemory(
  userId: string,
  memoryId: string
): Promise<{ deleted: boolean; id: string }> {
  return apiFetch<{ deleted: boolean; id: string }>(
    `/api/memories/${encodeURIComponent(memoryId)}?user_id=${encodeURIComponent(userId)}`,
    { method: 'DELETE' }
  );
}
