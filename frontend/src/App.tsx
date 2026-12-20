import { useEffect, useState } from 'react';
import { LoginPage } from './components/LoginPage';
import { ChatShell } from './components/ChatShell';
import { AuthUser } from './types/chat';

const STORAGE_KEY = 'gfh_auth_user';

function loadStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthUser;
    return parsed?.userId ? parsed : null;
  } catch {
    return null;
  }
}

export function App() {
  const [authUser, setAuthUser] = useState<AuthUser | null>(() => loadStoredUser());

  useEffect(() => {
    try {
      if (authUser) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(authUser));
      } else {
        localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // ignore storage quota errors
    }
  }, [authUser]);

  if (!authUser) {
    return <LoginPage onSuccess={(user) => setAuthUser(user)} />;
  }

  return (
    <ChatShell
      user={authUser}
      onLogout={() => setAuthUser(null)}
    />
  );
}

export default App;
