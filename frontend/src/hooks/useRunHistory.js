import { useCallback, useEffect, useState } from 'react'
import { listRuns } from '../api/runs'

const PAGE_SIZE = 20

export function useRunHistory() {
  const [offset, setOffset] = useState(0)
  const [reloadId, setReloadId] = useState(0)
  const [result, setResult] = useState({
    requestKey: '',
    data: null,
    error: '',
  })
  const requestKey = `${offset}:${reloadId}`

  useEffect(() => {
    let active = true

    listRuns({ limit: PAGE_SIZE, offset })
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
  }, [offset, reloadId, requestKey])

  const refresh = useCallback(() => {
    setReloadId((current) => current + 1)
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
    loading: result.requestKey !== requestKey,
    offset,
    pageSize: PAGE_SIZE,
    refresh,
    goToNextPage,
    goToPreviousPage,
  }
}
