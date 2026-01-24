# FirstLook Frontend

Next.js frontend for FirstLook MVP.

## Setup

```bash
cd frontend
npm install
```

## Development

```bash
npm run dev
```

The app will be available at `http://localhost:3000`.

Make sure the API server is running at `http://localhost:8000` (or set `NEXT_PUBLIC_API_URL` environment variable).

## Environment Variables

Create a `.env.local` file:

```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Build

```bash
npm run build
npm start
```

## Deploy to Vercel

The frontend is configured to deploy to Vercel. Push to your repository and connect it to Vercel for automatic deployments.
