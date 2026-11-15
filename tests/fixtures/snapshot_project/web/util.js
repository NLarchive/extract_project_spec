function slug(text) {
  return text.trim().toLowerCase().replace(/ /g, '-');
}

module.exports = { slug };
