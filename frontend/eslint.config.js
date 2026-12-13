import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import eslintConfigPrettier from 'eslint-config-prettier/flat'
import { defineConfig, globalIgnores } from 'eslint/config'

// Provider and user strings must never reach the page as HTML.
const htmlInjection = [
  {
    selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
    message: 'Render text as React children; never inject HTML.',
  },
  {
    selector: "Property[key.name='dangerouslySetInnerHTML']",
    message: 'Render text as React children; never inject HTML.',
  },
  {
    selector:
      'AssignmentExpression > MemberExpression.left[property.name=/^(innerHTML|outerHTML)$/]',
    message: 'Set textContent or build DOM nodes; never assign HTML.',
  },
  {
    selector:
      'AssignmentExpression > MemberExpression.left[computed=true][property.value=/^(innerHTML|outerHTML)$/]',
    message: 'Set textContent or build DOM nodes; never assign HTML.',
  },
  {
    selector: "CallExpression[callee.property.name='insertAdjacentHTML']",
    message: 'Use insertAdjacentText or DOM nodes; never insert HTML.',
  },
  {
    selector: 'CallExpression[callee.property.name=/^setHTML(Unsafe)?$/]',
    message:
      'MapLibre popups use setText or setDOMContent with text nodes; setHTML does not sanitise.',
  },
  {
    selector:
      "CallExpression:matches([callee.object.name='document'], [callee.object.property.name='document'])[callee.property.name=/^(write|writeln)$/]",
    message: 'Build DOM nodes; never write HTML into the document.',
  },
  {
    selector: "CallExpression[callee.property.name='createContextualFragment']",
    message: 'Build DOM nodes; never parse HTML into a fragment.',
  },
]

export default defineConfig([
  globalIgnores(['dist', 'coverage', 'src/api/schema.d.ts', 'src/test/fixtures']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
    rules: {
      'no-restricted-syntax': ['error', ...htmlInjection],
      // Strings never run as code either.
      'no-eval': 'error',
      'no-new-func': 'error',
      'no-implied-eval': 'error',
    },
  },
  {
    // Test helpers are never hot-reloaded.
    files: ['src/test/**/*.{ts,tsx}', 'src/**/*.test.{ts,tsx}'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
  eslintConfigPrettier,
])
