import { nextTick, onUnmounted, watch } from 'vue'

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

// Shared stack across sequential/chained modals (e.g. DetailModal -> SubscribeModal)
let activeModalCount = 0
let rootTriggerElement = null

export function useModalFocus({ showGetter, dialogRef, initialFocusRef, onClose }) {
  let isTrackedOpen = false

  function onKeydown(e) {
    if (!showGetter()) return
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      onClose()
      return
    }
    if (e.key === 'Tab' && dialogRef.value) {
      const focusables = Array.from(dialogRef.value.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
        (el) => el.offsetParent !== null
      )
      if (!focusables.length) return
      const first = focusables[0]
      const last = focusables[focusables.length - 1]
      if (e.shiftKey) {
        if (document.activeElement === first || !dialogRef.value.contains(document.activeElement)) {
          e.preventDefault()
          last.focus()
        }
      } else if (document.activeElement === last || !dialogRef.value.contains(document.activeElement)) {
        e.preventDefault()
        first.focus()
      }
    }
  }

  function detachListener() {
    window.removeEventListener('keydown', onKeydown, true)
  }

  watch(showGetter, async (open) => {
    if (open) {
      if (!isTrackedOpen) {
        // Keep an existing valid root trigger if transitioning directly from another modal in the same tick
        const hasValidRoot =
          rootTriggerElement &&
          typeof rootTriggerElement.focus === 'function' &&
          document.contains(rootTriggerElement)
        if (activeModalCount === 0 && !hasValidRoot) {
          rootTriggerElement = document.activeElement
        }
        activeModalCount += 1
        isTrackedOpen = true
      }
      window.addEventListener('keydown', onKeydown, true)
      await nextTick()
      if (initialFocusRef?.value && typeof initialFocusRef.value.focus === 'function') {
        initialFocusRef.value.focus()
      } else if (dialogRef.value && typeof dialogRef.value.focus === 'function') {
        dialogRef.value.focus()
      }
      return
    }

    detachListener()
    if (isTrackedOpen) {
      activeModalCount = Math.max(activeModalCount - 1, 0)
      isTrackedOpen = false
    }
    // Wait two microtask ticks so chained modal transitions (Detail -> Subscribe) settle before restoring
    await nextTick()
    await nextTick()
    if (activeModalCount === 0) {
      const target = rootTriggerElement
      rootTriggerElement = null
      if (target && typeof target.focus === 'function' && document.contains(target)) {
        target.focus()
      }
    }
  })

  onUnmounted(() => {
    detachListener()
    if (isTrackedOpen) {
      activeModalCount = Math.max(activeModalCount - 1, 0)
      isTrackedOpen = false
    }
  })
}
