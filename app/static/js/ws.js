(function(){
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  const feed = document.getElementById('feed');
  const notifications = document.getElementById('notifications');

  ws.addEventListener('open', () => {
    console.log('WS connected');
  });

  ws.addEventListener('message', (e) => {
    try {
      const data = JSON.parse(e.data);
      if (data.type === 'new_match') {
        const node = document.createElement('div');
        node.className = 'p-3 mb-2 bg-green-50 border-l-4 border-green-400';
        const home = data.fixture.teams?.home?.name || 'Home';
        const away = data.fixture.teams?.away?.name || 'Away';
        node.innerHTML = `<strong>New Match:</strong> ${home} vs ${away}`;
        if (feed) feed.prepend(node);

        if (notifications) {
          const n = document.createElement('div');
          n.className = 'bg-blue-50 p-2 mb-2 rounded';
          n.innerText = `New match: ${home} vs ${away}`;
          notifications.prepend(n);
          setTimeout(()=> n.remove(), 7000);
        }
      } else if (data.echo) {
        console.log('echo', data.echo);
      }
    } catch(err) { console.warn('ws parse', err); }
  });

})();
