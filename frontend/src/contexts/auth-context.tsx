"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  login as loginRequest,
  logout as logoutRequest,
  getCurrentUser,
  type User,
  type LoginCredentials,
} from "../lib/auth";

import { ApiError } from "../lib/api";

interface AuthContextValue {
  user: User | null;
  csrfToken: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  sessionError: string | null;
  login: (credentials: LoginCredentials) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(
  undefined,
);

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [user, setUser] = useState<User | null>(null);
  const [csrfToken, setCsrfToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [sessionError, setSessionError] = useState<string | null>(
    null,
  );

  // Restore the authenticated session after a page refresh.
  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      try {
        const session = await getCurrentUser();

        if (!cancelled) {
          setUser(session.user);
          setCsrfToken(session.csrfToken);
          setSessionError(null);
        }
      } catch (error) {
        if (!cancelled) {
          setUser(null);
          setCsrfToken(null);

          if (error instanceof ApiError && error.status === 401) {
            setSessionError(null);
          } else {
            setSessionError("Unable to verify your session.");
          }
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    void restoreSession();

    return () => {
      cancelled = true;
    };
  }, []);

  // Authenticate the user and store session information.
  async function login(
    credentials: LoginCredentials,
  ): Promise<void> {
    setIsLoading(true);
    setSessionError(null);

    try {
      const session = await loginRequest(credentials);

      setUser(session.user);
      setCsrfToken(session.csrfToken);
    } finally {
      setIsLoading(false);
    }
  }

  // Revoke the authenticated session.
  async function logout(): Promise<void> {
    if (!csrfToken) {
      throw new Error("CSRF token is unavailable.");
    }

    setIsLoading(true);

    try {
      await logoutRequest(csrfToken);

      setUser(null);
      setCsrfToken(null);
      setSessionError(null);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setUser(null);
        setCsrfToken(null);
        setSessionError(null);
        return;
      }

      throw error;
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        csrfToken,
        isLoading,
        isAuthenticated: user !== null,
        sessionError,
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error(
      "useAuth must be used within an AuthProvider.",
    );
  }

  return context;
}