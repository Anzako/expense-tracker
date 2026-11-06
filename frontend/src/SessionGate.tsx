import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import App from "./App";
import { ApiError, request, SESSION_EXPIRED } from "./api";

type User = { id: string; email: string; display_name: string };

const message = (error: unknown) =>
  error instanceof Error ? error.message : "Nie udało się wykonać operacji.";

// Aborting on unmount prevents an old account/group request from updating a new view.
function useAction() {
  const controller = useRef<AbortController | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => controller.current?.abort(), []);
  async function run(
    action: (signal: AbortSignal) => Promise<void>,
    onExpired?: () => void,
  ) {
    if (controller.current && !controller.current.signal.aborted) return;
    const current = new AbortController();
    controller.current = current;
    setError("");
    setPending(true);
    try {
      await action(current.signal);
    } catch (err) {
      if (!current.signal.aborted) {
        if (err instanceof ApiError && err.status === 401 && onExpired)
          onExpired();
        else setError(message(err));
      }
    } finally {
      if (!current.signal.aborted) {
        controller.current = null;
        setPending(false);
      }
    }
  }
  return { pending, error, run, clearError: () => setError("") };
}

function ErrorNotice({ text }: { text: string }) {
  return text ? (
    <p className="form-error" role="alert">
      {text}
    </p>
  ) : null;
}

function AuthForm({ onLogin }: { onLogin: (user: User) => void }) {
  const [register, setRegister] = useState(false);
  const [notice, setNotice] = useState("");
  const action = useAction();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const email = String(data.get("email")).trim();
    const password = String(data.get("password"));
    void action.run(async (signal) => {
      if (register) {
        await request<User>("/api/auth/register", {
          signal,
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            display_name: String(data.get("display_name")).trim(),
          }),
        });
        if (signal.aborted) return;
        form.reset();
        setRegister(false);
        setNotice("Konto utworzone. Zaloguj się, aby zacząć.");
      } else {
        let session: { user: User };
        try {
          session = await request<{ user: User }>("/api/auth/login", {
            signal,
            method: "POST",
            body: JSON.stringify({ email, password }),
          });
        } catch (err) {
          if (err instanceof ApiError && err.status === 401)
            throw new Error("Nieprawidłowy e-mail lub hasło.", {
              cause: err,
            });
          throw err;
        }
        if (!signal.aborted) onLogin(session.user);
      }
    });
  }
  return (
    <section className="account-card auth-card" aria-labelledby="auth-heading">
      <span className="eyebrow">WSPÓLNE WYDATKI, WŁASNE KONTO</span>
      <h1 id="auth-heading">
        {register ? "Zacznijmy od Ciebie." : "Dobrze Cię widzieć."}
      </h1>
      <p className="muted">
        {register
          ? "Utwórz konto, a potem załóż swoją pierwszą grupę."
          : "Zaloguj się do swoich grup i uczestników."}
      </p>
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <form onSubmit={submit} key={String(register)}>
        <fieldset disabled={action.pending}>
          <label>
            Adres e-mail
            <input
              name="email"
              type="email"
              autoComplete="username"
              required
              maxLength={254}
            />
          </label>
          {register && (
            <>
              <label>
                Jak Cię wyświetlać?
                <input
                  name="display_name"
                  autoComplete="nickname"
                  required
                  maxLength={100}
                />
              </label>
            </>
          )}
          <label>
            Hasło
            <input
              name="password"
              type="password"
              autoComplete={register ? "new-password" : "current-password"}
              minLength={register ? 15 : 1}
              maxLength={128}
              required
            />
          </label>
          {register && (
            <p className="field-hint">
              15–128 znaków. Możesz używać spacji i polskich liter.
            </p>
          )}
          <ErrorNotice text={action.error} />
          <button className="primary" type="submit">
            {action.pending
              ? "Chwila…"
              : register
                ? "Utwórz konto"
                : "Zaloguj się"}
          </button>
        </fieldset>
      </form>
      <button
        className="text-button"
        disabled={action.pending}
        onClick={() => {
          action.clearError();
          setRegister(!register);
          setNotice("");
        }}
      >
        {register
          ? "Masz już konto? Zaloguj się"
          : "Nie masz konta? Zarejestruj się"}
      </button>
    </section>
  );
}

export default function SessionGate() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const logout = useAction();

  useEffect(() => {
    const expired = () => {
      setUser(null);
      setError("Sesja wygasła. Zaloguj się ponownie.");
    };
    window.addEventListener(SESSION_EXPIRED, expired);
    return () => window.removeEventListener(SESSION_EXPIRED, expired);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void request<User>("/api/auth/me", { signal: controller.signal })
      .then((account) => {
        if (!controller.signal.aborted) setUser(account);
      })
      .catch((err: unknown) => {
        if (
          !controller.signal.aborted &&
          !(err instanceof ApiError && err.status === 401)
        )
          setError(message(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setChecking(false);
      });
    return () => controller.abort();
  }, [attempt]);

  if (checking)
    return (
      <p className="auth-card" role="status">
        Sprawdzanie sesji…
      </p>
    );
  if (!user)
    return (
      <div className="auth-card">
        <ErrorNotice text={error} />
        {error && (
          <button
            type="button"
            className="secondary"
            onClick={() => {
              setError("");
              setChecking(true);
              setAttempt(attempt + 1);
            }}
          >
            Sprawdź sesję ponownie
          </button>
        )}
        <AuthForm
          onLogin={(account) => {
            setError("");
            setUser(account);
          }}
        />
      </div>
    );
  return (
    <>
      <div className="session-bar">
        <span>{user.display_name}</span>
        <button
          type="button"
          className="secondary"
          disabled={logout.pending}
          onClick={() =>
            void logout.run(
              async (signal) => {
                await request<void>("/api/auth/logout", {
                  method: "POST",
                  signal,
                });
                if (!signal.aborted) setUser(null);
              },
              () => setUser(null),
            )
          }
        >
          Wyloguj się
        </button>
        <ErrorNotice text={logout.error} />
      </div>
      <App key={user.id} />
    </>
  );
}
