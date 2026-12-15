import {
  createContext,
  ReactNode,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { initializeApp } from "firebase/app";
import {
  getAuth,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  signOut as firebaseSignOut,
  User,
} from "firebase/auth";
import { authApi } from "@/api/endpoints";

type IdentityContextValue = {
  isLoaded: boolean;
  isSignedIn: boolean;
  user: User | null;
  getToken: () => Promise<string | null>;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const IdentityContext = createContext<IdentityContextValue | null>(null);

export function isIdentityConfigured() {
  return Boolean(
    import.meta.env.VITE_FIREBASE_API_KEY &&
    import.meta.env.VITE_FIREBASE_AUTH_DOMAIN &&
    import.meta.env.VITE_FIREBASE_PROJECT_ID &&
    import.meta.env.VITE_FIREBASE_APP_ID,
  );
}

export function IdentityProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoaded, setLoaded] = useState(false);

  const auth = useMemo(() => {
    if (!isIdentityConfigured()) return null;
    const app = initializeApp({
      apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
      authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
      projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
      appId: import.meta.env.VITE_FIREBASE_APP_ID,
    });
    return getAuth(app);
  }, []);

  useEffect(() => {
    if (!auth) {
      setLoaded(true);
      return;
    }
    return onAuthStateChanged(auth, (nextUser) => {
      setUser(nextUser);
      setLoaded(true);
    });
  }, [auth]);

  const value = useMemo<IdentityContextValue>(() => ({
    isLoaded,
    isSignedIn: Boolean(user),
    user,
    getToken: async () => (user ? user.getIdToken() : null),
    signIn: async (email, password) => {
      if (!auth) throw new Error("Identity Platform is not configured");
      await signInWithEmailAndPassword(auth, email, password);
    },
    signUp: async (email, password) => {
      if (!auth) throw new Error("Identity Platform is not configured");
      await createUserWithEmailAndPassword(auth, email, password);
    },
    signOut: async () => {
      await authApi.logout();
      if (auth) await firebaseSignOut(auth);
    },
  }), [auth, isLoaded, user]);

  return <IdentityContext.Provider value={value}>{children}</IdentityContext.Provider>;
}

export function useIdentity() {
  const value = useContext(IdentityContext);
  if (!value) throw new Error("useIdentity must be used inside IdentityProvider");
  return value;
}
