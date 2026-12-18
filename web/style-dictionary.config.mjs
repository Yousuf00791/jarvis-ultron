export default {
  source: ['web/tokens.json'],
  platforms: {
    css: {
      transformGroup: 'css',
      buildPath: 'src/jarvis_ultron/static/',
      files: [{ destination: 'tokens.css', format: 'css/variables' }],
    },
  },
};
