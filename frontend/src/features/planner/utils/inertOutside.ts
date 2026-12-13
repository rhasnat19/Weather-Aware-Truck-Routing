/** Marks everything outside `root` inert (except elements in `keep`), as a modal needs; returns the undo. */
export function inertOutside(
  root: HTMLElement,
  keep: readonly (Element | null)[] = [],
): () => void {
  const changed: Element[] = []
  let node: Element = root
  while (node.parentElement) {
    for (const sibling of node.parentElement.children) {
      const kept = keep.some((element) => element !== null && sibling.contains(element))
      if (sibling === node || kept || sibling.hasAttribute('inert')) continue
      sibling.setAttribute('inert', '')
      changed.push(sibling)
    }
    node = node.parentElement
  }
  return () => {
    for (const element of changed) element.removeAttribute('inert')
  }
}
