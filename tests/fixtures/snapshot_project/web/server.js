const express = require('express');
const { slug } = require('./util');

const app = express();

app.get('/items/:name', (req, res) => {
  res.json({ slug: slug(req.params.name) });
});

app.listen(3000);
