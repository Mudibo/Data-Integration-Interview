import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  currentUser,
  logout as logoutRequest,
  restoreSession,
  startLogin,
  verifyLoginOtp,
} from '../api/auth'
import {
  ApiError,
  setAccessToken,
} from '../api/client'
import { SESSION_EXPIRED_EVENT } from '../api/events'
import type { CurrentUser, OtpChallenge } from '../api/types'

interface AuthContextValue {
  user: CurrentUser | null
  loading: boolean
  restoreError: string
  beginLogin: (email: string, password: string) => Promise<OtpChallenge>
  verifyOtp: (challengeId: string, otp: string) => Promise<CurrentUser>
  signOut: () => Promise<void>
  clearSession: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null)
  const [loading, setLoading] = useState(true)
  const [restoreError, setRestoreError] = useState('')

  useEffect(() => {
    let active = true
    restoreSession()
      .then((restoredUser) => {
        if (active) setUser(restoredUser)
      })
      .catch((error: unknown) => {
        setAccessToken(null)
        if (!active) return
        if (error instanceof ApiError && error.status === 401) {
          setUser(null)
        } else {
          setRestoreError(
            error instanceof Error
              ? error.message
              : 'Could not restore the administrator session.',
          )
          setUser(null)
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    function handleSessionExpired() {
      setUser(null)
      setAccessToken(null)
      setRestoreError('Your session expired. Please sign in again.')
    }
    window.addEventListener(SESSION_EXPIRED_EVENT, handleSessionExpired)
    return () =>
      window.removeEventListener(SESSION_EXPIRED_EVENT, handleSessionExpired)
  }, [])

  const beginLogin = useCallback(
    (email: string, password: string) => startLogin(email, password),
    [],
  )

  const verifyOtp = useCallback(
    async (challengeId: string, otp: string) => {
      await verifyLoginOtp(challengeId, otp)
      try {
        const signedInUser = await currentUser()
        setUser(signedInUser)
        return signedInUser
      } catch (error) {
        setAccessToken(null)
        throw error
      }
    },
    [],
  )

  const signOut = useCallback(async () => {
    try {
      await logoutRequest()
    } finally {
      setUser(null)
      setAccessToken(null)
    }
  }, [])

  const clearSession = useCallback(() => {
    setUser(null)
    setAccessToken(null)
  }, [])

  const value = useMemo(
    () => ({
      user,
      loading,
      restoreError,
      beginLogin,
      verifyOtp,
      signOut,
      clearSession,
    }),
    [
      user,
      loading,
      restoreError,
      beginLogin,
      verifyOtp,
      signOut,
      clearSession,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider.')
  return value
}
