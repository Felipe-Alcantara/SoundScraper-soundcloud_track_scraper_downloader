const USERNAME_PATTERN = /^[a-z0-9_-]+$/i

// on.soundcloud.com é o link curto de compartilhar; o backend troca pelo destino.
const SOUNDCLOUD_HOSTS = ['soundcloud.com', 'www.soundcloud.com', 'on.soundcloud.com']

function isSoundCloudHost(hostname) {
  return SOUNDCLOUD_HOSTS.includes(hostname)
}

export function isValidSoundCloudInput(value) {
  const trimmed = value.trim()
  if (!trimmed) return false

  const candidate = trimmed.includes('://') ? trimmed : `https://${trimmed}`
  try {
    const url = new URL(candidate)
    if (isSoundCloudHost(url.hostname)) {
      return url.pathname.split('/').filter(Boolean).length > 0
    }
  } catch {
    return false
  }

  return USERNAME_PATTERN.test(trimmed)
}
