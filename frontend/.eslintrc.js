module.exports = {
  env: {
    browser: true,
    es2022: true,
  },
  extends: [
    'eslint:recommended',
  ],
  parserOptions: {
    ecmaVersion: 2022,
    sourceType: 'script',
  },
  rules: {
    // Error prevention
    'no-console': 'warn',
    'no-unused-vars': 'error',
    'no-undef': 'error',
    'no-redeclare': 'error',
    
    // Best practices
    'prefer-const': 'error',
    'no-var': 'error',
    'eqeqeq': 'error',
    'curly': 'error',
    'no-eval': 'error',
    'no-implied-eval': 'error',
    
    // Style consistency
    'semi': ['error', 'always'],
    'quotes': ['error', 'single', { 'avoidEscape': true }],
    'indent': ['error', 2, { 'SwitchCase': 1 }],
    'comma-dangle': ['error', 'es5'],
    'object-shorthand': 'error',
    
    // Function rules
    'no-unused-expressions': 'error',
    'consistent-return': 'error',
    'default-case': 'warn',
  },
  
  globals: {
    'API_BASE_URL': 'readonly',
    'REQUEST_TIMEOUT': 'readonly',
    'LegalEagleApp': 'readonly',
    'fetch': 'readonly',
    'console': 'readonly',
    'document': 'readonly',
    'window': 'readonly',
    'setTimeout': 'readonly',
    'clearTimeout': 'readonly',
    'setInterval': 'readonly',
    'AbortController': 'readonly',
  },
};