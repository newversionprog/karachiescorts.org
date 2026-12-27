import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
import {defineConfig, type Plugin} from 'vite';

const rootDir = path.dirname(fileURLToPath(import.meta.url));

const routeEntries: Array<{name: string; path: string; file: string}> = [
  {name: 'main', path: '/', file: 'index.html'},
  {name: 'gallery', path: '/gallery', file: 'gallery/index.html'},
  {name: 'about', path: '/about-us', file: 'about-us/index.html'},
  {name: 'contact', path: '/contact', file: 'contact/index.html'},
  {name: 'blog', path: '/blog', file: 'blog/index.html'},
  {name: 'article', path: '/independent-vs-agency-escorts-karachi', file: 'independent-vs-agency-escorts-karachi/index.html'},
  {name: 'bookingGuide', path: '/booking-guide-karachi', file: 'booking-guide-karachi/index.html'},
  {name: 'marriottPc', path: '/marriott-and-pc-hotel-karachi', file: 'marriott-and-pc-hotel-karachi/index.html'},
  {name: 'avariTowers', path: '/avari-towers-karachi', file: 'avari-towers-karachi/index.html'},
  {name: 'beachLuxury', path: '/beach-luxury-hotel-karachi', file: 'beach-luxury-hotel-karachi/index.html'},
  {name: 'hotelMehran', path: '/hotel-mehran-karachi', file: 'hotel-mehran-karachi/index.html'},
  {name: 'clifton', path: '/clifton-escorts', file: 'clifton-escorts/index.html'},
  {name: 'dha', path: '/dha-karachi-escorts', file: 'dha-karachi-escorts/index.html'},
  {name: 'clubRoad', path: '/club-road-civil-lines-escorts', file: 'club-road-civil-lines-escorts/index.html'},
  {name: 'shahrahFaisal', path: '/shahrah-e-faisal-escorts', file: 'shahrah-e-faisal-escorts/index.html'},
  {name: 'gulshanIqbal', path: '/gulshan-e-iqbal-escorts', file: 'gulshan-e-iqbal-escorts/index.html'},
  {name: 'privacy', path: '/privacy-policy', file: 'privacy-policy/index.html'},
  {name: 'terms', path: '/terms', file: 'terms/index.html'},
  {name: 'notFound', path: '/404', file: '404.html'},
];

const mpaHtmlRoutes: Record<string, string> = {};
for (const entry of routeEntries) {
  if (entry.path === '/') {
    mpaHtmlRoutes['/'] = entry.file;
    mpaHtmlRoutes['/index.html'] = entry.file;
  } else if (entry.path === '/404') {
    mpaHtmlRoutes['/404'] = entry.file;
    mpaHtmlRoutes['/404.html'] = entry.file;
  } else {
    mpaHtmlRoutes[entry.path] = entry.file;
    mpaHtmlRoutes[`${entry.path}/`] = entry.file;
    mpaHtmlRoutes[`${entry.path}/index.html`] = entry.file;
  }
}

const rollupInput: Record<string, string> = {};
for (const entry of routeEntries) {
  rollupInput[entry.name] = path.resolve(rootDir, entry.file);
}

function mpaDevFallbackPlugin(): Plugin {
  return {
    name: 'mpa-dev-fallback',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        if (!req.url || req.method !== 'GET') {
          return next();
        }
        const urlPath = req.url.split('?')[0];
        if (
          urlPath === '/independent-vs-agency-concierge-karachi' ||
          urlPath === '/independent-vs-agency-concierge-karachi/'
        ) {
          res.statusCode = 301;
          res.setHeader('Location', '/independent-vs-agency-escorts-karachi/');
          res.end();
          return;
        }
        if (
          urlPath.startsWith('/@') ||
          urlPath.startsWith('/src/') ||
          urlPath.startsWith('/assets/') ||
          urlPath.startsWith('/node_modules/') ||
          urlPath === '/favicon.svg' ||
          urlPath === '/robots.txt' ||
          urlPath === '/sitemap.xml' ||
          urlPath === '/site.webmanifest' ||
          urlPath === '/llms.txt'
        ) {
          return next();
        }

        const matchedFile = mpaHtmlRoutes[urlPath];
        if (matchedFile) {
          const fullPath = path.resolve(rootDir, matchedFile);
          if (fs.existsSync(fullPath)) {
            const rawHtml = fs.readFileSync(fullPath, 'utf-8');
            const transformed = await server.transformIndexHtml(req.url, rawHtml);
            res.statusCode = 200;
            res.setHeader('Content-Type', 'text/html; charset=utf-8');
            res.end(transformed);
            return;
          }
        }

        if (!path.extname(urlPath) || urlPath.endsWith('.html')) {
          const notFoundPath = path.resolve(rootDir, '404.html');
          if (fs.existsSync(notFoundPath)) {
            const rawHtml = fs.readFileSync(notFoundPath, 'utf-8');
            const transformed = await server.transformIndexHtml(req.url, rawHtml);
            res.statusCode = 404;
            res.setHeader('Content-Type', 'text/html; charset=utf-8');
            res.end(transformed);
            return;
          }
        }

        return next();
      });
    },
  };
}

export default defineConfig(() => {
  return {
    appType: 'mpa' as const,
    plugins: [mpaDevFallbackPlugin(), react(), tailwindcss()],
    build: {
      rollupOptions: {
        input: rollupInput,
      },
    },
    optimizeDeps: {
      include: ['react', 'react-dom', 'react-dom/client', 'lucide-react'],
    },
    resolve: {
      dedupe: ['react', 'react-dom'],
      alias: {
        '@': path.resolve(rootDir, '.'),
      },
    },
    server: {
      hmr: process.env.DISABLE_HMR !== 'true',
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
  };
});
