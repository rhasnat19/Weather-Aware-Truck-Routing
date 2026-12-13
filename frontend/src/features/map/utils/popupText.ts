/** An element holding plain text: popups never take HTML, because names and reasons come from outside. */
export function textElement(
  tag: 'p' | 'span' | 'li',
  className: string,
  text: string,
): HTMLElement {
  const element = document.createElement(tag)
  element.className = className
  element.textContent = text
  return element
}
