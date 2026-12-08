// A page's first view, written by the page's own script under node. On stdin, JSON:
//   { src: the script's text, global: the name it exports on window, meta: what its setup() takes, args: compose()'s }
// The script must export { setup, compose } and return before it touches a document. Prints compose()'s result.
var chunks = [];
process.stdin.on('data', function (c) { chunks.push(c); }).on('end', function () {
  var job = JSON.parse(Buffer.concat(chunks).toString('utf8')), window = {};
  new Function('window', job.src)(window);
  var api = window[job.global];
  api.setup(job.meta);
  process.stdout.write(JSON.stringify(api.compose.apply(null, job.args)));
});
