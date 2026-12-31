// 메뉴에 화면 연결
import { MENUS } from '../core/registry.js';
import { mountBoard, renderBoard } from '../views/board.js?v=2';
import { mountCloud, renderCloud } from '../views/cloud.js?v=2';
import { mountCustomers, renderCustomers } from '../views/customers.js?v=2';
import { mountDiagrams, renderDiagrams } from '../views/diagrams.js';
import { mountDocuments, renderDocuments } from '../views/documents.js';
import { mountHistory, renderHistory } from '../views/history.js';
import { mountHome, renderHome } from '../views/home.js?v=2';
import { mountObserve, renderObserve } from '../views/observe.js?v=1';
import { mountMail, renderMail } from '../views/mail.js';
import { mountSongs, renderSongs } from '../views/songs.js';
import { mountYouTube, renderYouTube } from '../views/youtube.js';
import { mountSettings, renderSettings } from '../views/settings.js?v=4';
import { mountTodos, renderTodos } from '../views/todos.js';
import { mountVault, renderVault } from '../views/vault.js';

// 각 메뉴에 화면(render)과 데이터 연결(mount)을 붙입니다.
const VIEWS = {
  menu1: { render: renderHome, mount: mountHome },
  menu2: { render: renderDiagrams, mount: mountDiagrams },
  menu3: { render: renderBoard, mount: mountBoard },
  menu4: { render: renderDocuments, mount: mountDocuments },
  menu5: { render: renderSettings, mount: mountSettings },
  menu6: { render: renderMail, mount: mountMail },
  menu7: { render: renderTodos, mount: mountTodos },
  menu9: { render: renderVault, mount: mountVault },
  menu10: { render: renderHistory, mount: mountHistory },
  menu11: { render: renderCloud, mount: mountCloud },
  menu12: { render: renderCustomers, mount: mountCustomers },
  menu13: { render: renderObserve, mount: mountObserve },
  menu14: { render: renderSongs, mount: mountSongs },
  menu15: { render: renderYouTube, mount: mountYouTube },
};
MENUS.forEach((m) => Object.assign(m, VIEWS[m.id]));
