// Le live-endpoints.json, confirma que o backend responde e devolve a URL viva (ou null).
;(() => {
  'use strict'
  const REPO = 'dgrychard-commits/rychard-studio'
  const here = document.currentScript.src
  const SAFE = /^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/
  const getJson = async (url, opts) => {
    const res = await fetch(url, { cache: 'no-store', ...opts })
    if (!res.ok) throw new Error(String(res.status))
    return res.json()
  }
  const sources = [
    () => getJson(new URL('live-endpoints.json?t=' + Date.now(), here)),
    // copia do Pages demora um deploy; a API do GitHub ja tem o valor novo
    () => getJson(`https://api.github.com/repos/${REPO}/contents/site/live-endpoints.json`, {
      headers: { Accept: 'application/vnd.github.raw+json' },
    }),
  ]
  const alive = async (base) => {
    if (!base || !SAFE.test(base)) return false
    try {
      const data = await getJson(base + '/api/health', { signal: AbortSignal.timeout(6000) })
      return data.ok !== false
    } catch {
      return false
    }
  }
  window.liveBase = async (key) => {
    for (const read of sources) {
      try {
        const base = (await read())[key]
        if (await alive(base)) return base
      } catch {}
    }
    return null
  }
})()
