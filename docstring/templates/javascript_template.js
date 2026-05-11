/**
 * javascript_template.js
 * =======================
 * Universal JSDoc template for JavaScript / TypeScript files.
 *
 * Shows the preferred format that docstring_checker.py validates against.
 * Place the /** block IMMEDIATELY above the symbol — no blank line between.
 *
 * Supported recognition styles (all detected by the checker):
 *   @param {Type} name - description    ← preferred full JSDoc
 *   @param name - description           ← minimal (no type)
 *   @param {Type} [name=default]        ← optional parameter
 */

/**
 * Parse a file and return an array of definition objects.
 *
 * @param {string} filePath - Absolute path to the file being parsed.
 * @param {object} [options] - Optional parsing configuration.
 * @param {boolean} [options.strict=false] - Raise on unexpected syntax when true.
 * @returns {Array<object>} Ordered array of definition objects; empty array if none found.
 * @throws {Error} If filePath does not exist or is not readable.
 */
export function parseFile(filePath, options = {}) {
  return [];
}

/**
 * Build a complete report from collected file data.
 *
 * @param {string} root - Absolute path to the project root directory.
 * @param {Array<Array>} fileReports - Array of [relPath, report] tuples.
 * @param {string} projectName - Display name used in output headings.
 * @returns {object} Report object with keys: summary, files, relations, flow, apis.
 */
export function buildReport(root, fileReports, projectName) {
  return {};
}

/**
 * Example class demonstrating JSDoc on a class and its methods.
 *
 * Describe the class responsibility here. Constructor parameters are
 * documented on the constructor method, not on the class itself.
 */
export class ExampleService {
  /**
   * Create an ExampleService instance.
   *
   * @param {string} name - Human-readable service identifier.
   * @param {number} [timeout=5000] - Request timeout in milliseconds.
   */
  constructor(name, timeout = 5000) {
    this.name = name;
    this.timeout = timeout;
  }

  /**
   * Execute the service operation and resolve with a result mapping.
   *
   * @param {string[]} items - Input items to process; must not be empty.
   * @param {boolean} [strict=false] - Throw on invalid items when true.
   * @returns {Promise<object>} Resolved mapping of item → result.
   */
  async execute(items, strict = false) {
    return {};
  }

  /**
   * Reset internal state to defaults.
   *
   * @returns {void}
   */
  reset() {
    // private-style reset — summary only is acceptable for internal methods
  }
}

/**
 * Normalise a raw string for internal processing.
 *
 * @param {string} raw - Input string to clean.
 * @returns {string|null} Trimmed string, or null if raw is blank.
 */
function normalise(raw) {
  const trimmed = raw.trim();
  return trimmed || null;
}
