import { useState } from "react";
import { useIdentity } from "@/lib/identity";
import { Navigate } from "react-router-dom";

export default function SignInPage() {
  const { isLoaded, isSignedIn, signIn } = useIdentity();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  // 🚨 CRITICAL
  if (!isLoaded) return null;

  if (isSignedIn) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <form
      className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-3 p-6"
      onSubmit={async (event) => {
        event.preventDefault();
        setError("");
        try {
          await signIn(email, password);
        } catch (err) {
          setError(err instanceof Error ? err.message : "Sign-in failed");
        }
      }}
    >
      <h1 className="text-2xl font-bold">Sign in</h1>
      <input className="rounded border p-3" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" required />
      <input className="rounded border p-3" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" required />
      {error && <p className="text-sm text-destructive">{error}</p>}
      <button className="rounded bg-primary p-3 text-primary-foreground" type="submit">Continue</button>
    </form>
  );
}
