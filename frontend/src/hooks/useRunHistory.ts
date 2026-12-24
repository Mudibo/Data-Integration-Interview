import { useCallback, useEffect, useState } from 'react'
import { listRuns } from '../api/runs'
import type { PaginatedRuns } from '../api/types'

const PAGE_SIZE = 20

export function useRunHistory(enabled = true) {
  const [offset, setOffset] = useState(0)
  const [reloadId, setReloadId] = useState(0)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [result, setResult] = useState({
    requestKey: '',
    data: null as PaginatedRuns | null,
    error: '',
  })
  const requestKey = `${offset}:${reloadId}:${search}:${status}`

  useEffect(() => {
    // Do not request runs until the caller has an authenticated session;
    // an early request without a bearer token caches a 401 for this key.
    if (!enabled) return
    let active = true

    listRuns({ limit: PAGE_SIZE, offset, search, status })
      .then((result) => {
        if (active) {
          setResult({ requestKey, data: result, error: '' })
        }
      })
      .catch((requestError) => {
        if (active) {
          setResult((current) => ({
            ...current,
            requestKey,
            error: requestError.message,
          }))
        }
      })

    return () => {
      active = false
    }
  }, [enabled, offset, reloadId, requestKey, search, status])

  const refresh = useCallback(() => {
    setReloadId((current) => current + 1)
  }, [])

  const updateSearch = useCallback((value: string) => {
    setSearch(value)
    setOffset(0)
  }, [])

  const updateStatus = useCallback((value: string) => {
    setStatus(value)
    setOffset(0)
  }, [])

  const goToPreviousPage = useCallback(() => {
    setOffset((current) => Math.max(0, current - PAGE_SIZE))
  }, [])

  const goToNextPage = useCallback(() => {
    setOffset((current) => current + PAGE_SIZE)
  }, [])
  const visibleData = result.data?.offset === offset ? result.data : null

  return {
    data: visibleData,
    error: result.requestKey === requestKey ? result.error : '',
    loading: enabled && result.requestKey !== requestKey,
    offset,
    pageSize: PAGE_SIZE,
    search,
    status,
    updateSearch,
    updateStatus,
    refresh,
    goToNextPage,
    goToPreviousPage,
  }
}
