import { useIdentity } from "@/lib/identity";
import { useEffect, useRef } from "react";
import { setupInterceptors } from "@/lib/api";

export function useApiAuth() {
  const { getToken, isLoaded, isSignedIn } = useIdentity();
  const identityTokenRef = useRef(getToken);
  identityTokenRef.current = getToken;

  useEffect(() => {
    setupInterceptors(() => identityTokenRef.current());
  }, []);

  return { isLoaded, isSignedIn };
}
