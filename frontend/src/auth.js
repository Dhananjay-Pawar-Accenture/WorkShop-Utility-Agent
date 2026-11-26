import { PublicClientApplication } from "@azure/msal-browser";

const tenant = import.meta.env.VITE_AAD_TENANT_ID;
const clientId = import.meta.env.VITE_AAD_CLIENT_ID;

// Auth is off when no tenant is configured (local dev).
export const authEnabled = Boolean(tenant && clientId);

export const scopes = [import.meta.env.VITE_AAD_API_SCOPE || `api://${clientId}/access_as_user`];

export const msal = authEnabled
  ? new PublicClientApplication({
      auth: {
        clientId,
        authority: `https://login.microsoftonline.com/${tenant}`,
        redirectUri: window.location.origin,
      },
      cache: { cacheLocation: "sessionStorage" },
    })
  : null;

export async function getToken() {
  if (!authEnabled) return null;
  const account = msal.getActiveAccount() || msal.getAllAccounts()[0];
  if (!account) return null;
  try {
    return (await msal.acquireTokenSilent({ scopes, account })).accessToken;
  } catch {
    await msal.acquireTokenRedirect({ scopes, account });
    return null;
  }
}

export const signIn = () => msal.loginRedirect({ scopes });
export const signOut = () => msal.logoutRedirect();
