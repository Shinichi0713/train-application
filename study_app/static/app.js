import { createFarmGame } from './farm3d.js?v=3d14';
import { createRoomScene } from './room3d.js?v=3d8';

(() => {
  const $ = (id) => document.getElementById(id);
  const state = {
    cfg: null,
    accounts: [],
    account: null,
    grade: 1,
    subject: 'math',
    topics: new Set(),
    count: 10,
    difficulty: 'auto',
    adaptive: false,
    quizId: null,
    questions: [],
    index: 0,
    correct: 0,
    earnedTotal: 0,
    challenge: null,
    stage: null,
    locked: false,
    view: 'drill',
    test: null,
    testGrade: 1,
    testSubject: 'math',
    testRun: null,
    farm: null,
    selectedCrop: 'cabbage',
    farmTimer: null,
    farmSignature: null,
    houseBubbleTimer: null,
    houseShopLoading: false,
    selectedGift: 'vegetable',
    selectedGiftAmount: 1,
    selectedGiftWorker: null,
    creatureGift: 'vegetable',
    creatureGiftAmount: 1,
  };

  const sections = { setup: $('setup'), quiz: $('quiz'), result: $('result') };
  const RES_NAMES = { vegetable: '野菜', fruit: 'くだもの', egg: 'たまご', milk: 'ミルク', carrot: 'にんじん', feed: '飼料', fish: 'さかな', big_fish: 'おおさかな', wood: '木材', stone: '石', coal: '石炭', iron: '鉄' };
  const resLabel = (key) => RES_NAMES[key] || key;
  const show = (name) => {
    Object.entries(sections).forEach(([key, el]) => el.classList.toggle('hidden', key !== name));
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function makeChip(text, selected, onClick, className = 'chip') {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className + (selected ? ' selected' : '');
    button.textContent = text;
    button.addEventListener('click', onClick);
    return button;
  }

  // ---------------- チャレンジ（学年と年齢の差でポイント増減） ----------------
  function expectedGrade(age) {
    return Math.max(1, Math.min(6, Number(age) - 6));
  }

  function challengeMeta(grade, account) {
    const age = account && account.age ? Number(account.age) : null;
    if (!age) {
      return {
        active: false, age: null, expected_grade: null, selected_grade: grade,
        difference: 0, multiplier: 1, percent: 0, label: 'ふつう',
      };
    }
    const expected = expectedGrade(age);
    const difference = grade - expected;
    let multiplier, label;
    if (difference >= 2) { multiplier = 1.5; label = 'すごいチャレンジ'; }
    else if (difference === 1) { multiplier = 1.3; label = 'チャレンジ'; }
    else if (difference === 0) { multiplier = 1.0; label = 'ふつう'; }
    else if (difference === -1) { multiplier = 0.8; label = 'やさしめ'; }
    else { multiplier = 0.6; label = 'ゆっくり'; }
    return {
      active: true, age, expected_grade: expected, selected_grade: grade,
      difference, multiplier, percent: Math.round((multiplier - 1) * 100), label,
    };
  }

  function challengeSummary(meta) {
    if (!meta || !meta.active) return '';
    const sign = meta.percent > 0 ? '+' : '';
    return `${meta.label} ×${meta.multiplier}（${sign}${meta.percent}%）`;
  }

  function updateChallengeHint() {
    const hint = $('challenge-hint');
    if (!hint) return;
    const meta = challengeMeta(state.grade, state.account);
    hint.className = 'hint challenge-hint';
    if (!meta.active) {
      hint.textContent = '年れいを 登録すると、学年に あわせて チャレンジ（ポイント増減）が つきます。';
      return;
    }
    const sign = meta.percent > 0 ? '+' : '';
    hint.textContent = `年れい${meta.age}さい → 想定 小${meta.expected_grade}。小${meta.selected_grade}は ${meta.label}（ポイント ×${meta.multiplier}／${sign}${meta.percent}%）`;
    if (meta.percent > 0) hint.classList.add('up');
    else if (meta.percent < 0) hint.classList.add('down');
  }

  async function loadLearningStage() {
    const hint = $('stage-hint');
    if (!hint) return;
    if (!state.account) {
      hint.textContent = 'アカウントをえらぶと、成績に合わせて かんたん→むずかしい順に じどうで 進めます。';
      hint.className = 'hint stage-hint';
      state.stage = null;
      return;
    }
    try {
      const stage = await api(`/api/learning-stage?account_id=${state.account.id}&subject=${encodeURIComponent(state.subject)}&grade=${state.grade}`);
      state.stage = stage;
      renderStageHint();
    } catch (error) {
      hint.textContent = '学習コースを よみこめませんでした。';
      hint.className = 'hint stage-hint';
    }
  }

  function renderStageHint() {
    const hint = $('stage-hint');
    if (!hint || !state.stage) return;
    const s = state.stage;
    const subjectLabel = state.subject === 'japanese' ? '国語' : '算数';
    const auto = state.difficulty === 'auto';
    let text = `${subjectLabel} 小${s.grade} の いまのコース: ${s.label}（せいかい ${s.accuracy}% / ${s.total}問）`;
    if (s.next_label && s.next_need) {
      text += `。つぎは ${s.next_label}: ${s.next_need}`;
    } else if (!s.next_label) {
      text += '。さい高コースまで とうたつ！';
    }
    if (auto) {
      text += '。おまかせでは、1回の中でも かんたん→むずかしい順に出題します。';
    } else {
      text += '。手動むずかしさでも、1回の中では かんたん→むずかしい順に出題します。';
    }
    hint.textContent = text;
    hint.className = 'hint stage-hint stage-' + s.stage;
  }

  function updateAccountAge(account) {
    const row = $('account-age-row');
    if (!row) return;
    row.classList.toggle('hidden', !account);
    if (account) $('account-age').value = account.age || '';
  }

  function updateBadge(account) {
    if (!account) {
      $('account-badge').textContent = 'アカウントを えらんでね';
      return;
    }
    $('account-badge').textContent =
      `${account.nickname} · Lv.${account.level} ${account.level_title} · 使える ${account.wallet} pt（累計 ${account.total_points}） · 連続${account.streak}`;
  }

  function syncAccount(updated) {
    state.account = updated;
    const index = state.accounts.findIndex((item) => item.id === updated.id);
    if (index >= 0) state.accounts[index] = updated;
    updateBadge(updated);
    updateAccountAge(updated);
    updateChallengeHint();
    loadLearningStage();
  }

  function renderAccounts() {
    const select = $('account-select');
    select.innerHTML = '';
    state.accounts.forEach((account) => {
      const option = document.createElement('option');
      option.value = String(account.id);
      option.textContent = `${account.nickname}（Lv.${account.level}・${account.total_points} pt${account.has_pin ? '・PINあり' : ''}）`;
      select.appendChild(option);
    });
    if (state.account) select.value = String(state.account.id);
  }

  async function selectAccount(accountId, options = {}) {
    const account = state.accounts.find((item) => item.id === accountId);
    if (!account) return;
    let pin = null;
    let trusted = Boolean(options.trusted);
    if (!trusted && account.has_pin) {
      pin = prompt(`${account.nickname} の PIN（4けた）を いれてね`);
      if (pin === null) return;
    }
    try {
      const updated = await api(`/api/accounts/${accountId}/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pin, trusted }),
      });
      state.accounts = await api('/api/accounts');
      syncAccount(updated);
      renderAccounts();
      state.test = null;
      state.testRun = null;
      localStorage.setItem('study_account_id', String(updated.id));
      await loadProgress();
      await loadAnalysis();
      if (state.view === 'farm') {
        await loadFarm();
        await loadTests();
      }
    } catch (error) {
      alert(error.message);
    }
  }

  function renderFilters() {
    const grades = $('grades');
    grades.innerHTML = '';
    state.cfg.grades.forEach((g) => {
      grades.appendChild(makeChip(g.label, g.value === state.grade, () => {
        state.grade = g.value;
        state.topics.clear();
        renderFilters();
        loadLearningStage();
      }));
    });

    const subjects = $('subjects');
    subjects.innerHTML = '';
    state.cfg.subjects.forEach((s) => {
      subjects.appendChild(makeChip(s.label, s.key === state.subject, () => {
        state.subject = s.key;
        state.topics.clear();
        renderFilters();
        loadLearningStage();
      }, 'chip subject-tab'));
    });

    const topics = $('topics');
    topics.innerHTML = '';
    const list = state.cfg.topics[state.subject][String(state.grade)] || [];
    list.forEach((t) => {
      const button = makeChip(t.label, state.topics.has(t.key), () => {
        if (state.topics.has(t.key)) state.topics.delete(t.key);
        else state.topics.add(t.key);
        renderFilters();
      }, 'topic');
      button.classList.toggle('selected', state.topics.has(t.key));
      topics.appendChild(button);
    });

    const diff = $('difficulty');
    if (!diff.options.length) {
      state.cfg.difficulties.forEach((d) => {
        const option = document.createElement('option');
        option.value = d.key;
        option.textContent = d.label;
        diff.appendChild(option);
      });
    }
    if (![...diff.options].some((o) => o.value === state.difficulty)) {
      state.difficulty = diff.options[0] ? diff.options[0].value : 'auto';
    }
    diff.value = state.difficulty;
    updateChallengeHint();
    renderStageHint();
  }

  async function api(path, options) {
    const response = await fetch(path, options);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || '通信に失敗しました');
    }
    return response.json();
  }

  async function startQuiz() {
    if (!state.account) {
      alert('まず アカウントを えらんでね');
      return;
    }
    try {
      const data = await api('/api/quiz', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          grade: state.grade,
          subject: state.subject,
          topics: Array.from(state.topics),
          count: state.count,
          difficulty: state.difficulty,
          adaptive: state.adaptive,
          account_id: state.account.id,
        }),
      });
      state.quizId = data.quiz_id;
      state.questions = data.questions;
      state.index = 0;
      state.correct = 0;
      state.earnedTotal = 0;
      state.challenge = data.challenge || null;
      state.stage = data.stage || state.stage;
      show('quiz');
      renderQuestion();
    } catch (error) {
      alert(error.message);
    }
  }

  function renderQuestion() {
    const question = state.questions[state.index];
    const total = state.questions.length;
    state.locked = false;

    $('progress-label').textContent = `${state.index + 1} / ${total} 問`;
    $('progress-bar').style.width = `${(state.index / total) * 100}%`;

    const passage = $('passage');
    passage.textContent = question.passage || '';
    passage.classList.toggle('hidden', !question.passage);
    $('question').textContent = question.prompt;

    const choices = $('choices');
    const inputArea = $('input-area');
    choices.innerHTML = '';
    inputArea.classList.toggle('hidden', question.choices.length > 0);
    choices.classList.toggle('hidden', question.choices.length === 0);

    question.choices.forEach((choice) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'choice';
      button.textContent = choice;
      button.addEventListener('click', () => submitAnswer(choice, button));
      choices.appendChild(button);
    });

    $('feedback').classList.add('hidden');
    $('next').classList.add('hidden');
    const input = $('answer-input');
    input.value = '';
    input.focus();
  }

  async function submitAnswer(value, button) {
    if (state.locked) return;
    state.locked = true;
    document.querySelectorAll('.choice').forEach((el) => { el.disabled = true; });
    $('submit').disabled = true;

    try {
      const result = await api(`/api/quiz/${state.quizId}/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question_id: state.questions[state.index].id, answer: value }),
      });
      if (result.correct) state.correct += 1;
      state.earnedTotal += result.earned;
      syncAccount(result.account);
      if (button) button.classList.add(result.correct ? 'correct' : 'wrong');

      const feedback = $('feedback');
      feedback.className = 'feedback ' + (result.correct ? 'ok' : 'ng');
      feedback.innerHTML = '';
      const headline = document.createElement('div');
      headline.textContent = result.correct ? 'せいかい！ 🎉' : 'おしい！ こたえは 「' + result.correct_answer + '」';
      const note = document.createElement('span');
      note.className = 'note';
      const summary = challengeSummary(result.challenge);
      note.textContent = `${result.explanation}　／　+${result.earned} pt（合計 ${result.account.total_points} pt）`;
      feedback.appendChild(headline);
      feedback.appendChild(note);
      if (summary) {
        const challengeLine = el('div', 'challenge-line' + (result.challenge.percent > 0 ? ' up' : result.challenge.percent < 0 ? ' down' : ''), summary);
        feedback.appendChild(challengeLine);
      }
      if (result.skill_gain) {
        const gain = result.skill_gain;
        const skillBox = el('div', 'skill-note');
        skillBox.textContent = gain.leveled_up
          ? `📈 ${gain.name} スキル レベルアップ！ Lv.${gain.before_level} → Lv.${gain.after_level}（${gain.title}）工房の設計図を チェック！`
          : `📈 ${gain.name} スキル +${gain.gained}（Lv.${gain.after_level}）`;
        feedback.appendChild(skillBox);
      }
      if (result.encounters && result.encounters.length) {
        result.encounters.forEach((enc) => {
          const box = document.createElement('div');
          box.className = 'encounter-note';
          box.textContent = `🤝 ${enc.message} 農場で雇えるようになりました！`;
          feedback.appendChild(box);
        });
      }
      feedback.classList.remove('hidden');

      const next = $('next');
      next.textContent = state.index + 1 >= state.questions.length ? '結果を見る ▶' : 'つぎの問題へ ▶';
      next.classList.remove('hidden');
    } catch (error) {
      alert(error.message);
      state.locked = false;
    } finally {
      $('submit').disabled = false;
    }
  }

  async function showResult() {
    try {
      const result = await api(`/api/quiz/${state.quizId}/result`);
      const rate = result.total ? Math.round((result.correct / result.total) * 100) : 0;
      const stars = rate >= 90 ? 3 : rate >= 70 ? 2 : rate >= 50 ? 1 : 0;
      $('stars').textContent = '★'.repeat(stars) + '☆'.repeat(3 - stars);
      $('result-title').textContent = stars === 3 ? 'よくできました！' : stars >= 1 ? 'いいがんばり！' : 'つぎは がんばろう！';
      $('result-detail').textContent = `${result.correct} / ${result.total} 問 せいかい（${rate}%）`;
      $('earned-points').textContent = `このクイズで +${state.earnedTotal} pt げっと！ 合計 ${state.account.total_points} pt`;
      const challenge = result.challenge || state.challenge;
      const resultChallenge = $('result-challenge');
      if (challenge && challenge.active) {
        const sign = challenge.percent > 0 ? '+' : '';
        resultChallenge.textContent = `チャレンジ：年れい${challenge.age}さい → 想定 小${challenge.expected_grade}／小${challenge.selected_grade}は ${challenge.label}（ポイント ×${challenge.multiplier}／${sign}${challenge.percent}%）`;
        resultChallenge.className = 'challenge-result' + (challenge.percent > 0 ? ' up' : challenge.percent < 0 ? ' down' : '');
      } else {
        resultChallenge.textContent = '年れいを 登録すると、チャレンジ倍率で ポイントが ふえます。';
        resultChallenge.className = 'challenge-result';
      }
      if (state.stage) {
        resultChallenge.textContent += ` ／ コース: ${state.stage.label}`;
      }

      const review = $('review');
      review.innerHTML = '';
      result.items.filter((item) => !item.correct).forEach((item) => {
        const div = document.createElement('div');
        div.className = 'review-item';
        const title = document.createElement('b');
        title.textContent = item.prompt;
        const note = document.createElement('div');
        note.textContent = `こたえ: ${item.correct_answer}／${item.explanation}`;
        div.appendChild(title);
        div.appendChild(note);
        review.appendChild(div);
      });
      show('result');
      await loadProgress();
      await loadAnalysis();
    } catch (error) {
      alert(error.message);
    }
  }

  function renderPointList(element, items, withTime) {
    element.innerHTML = '';
    items.forEach((item) => {
      const div = document.createElement('div');
      div.className = 'point-item';
      const label = document.createElement('span');
      label.textContent = item.reason + (withTime ? `（${item.created_at}）` : '');
      const amount = document.createElement('span');
      amount.className = 'plus';
      amount.textContent = `+${item.amount}`;
      div.appendChild(label);
      div.appendChild(amount);
      element.appendChild(div);
    });
    if (!items.length) element.textContent = 'まだ ありません';
  }

  async function loadProgress() {
    if (!state.account) return;
    try {
      const data = await api(`/api/progress?account_id=${state.account.id}`);
      syncAccount(data.account);

      const stats = $('progress-summary');
      stats.innerHTML = '';
      [
        { label: 'ポイント', value: data.account.total_points },
        { label: 'レベル', value: `Lv.${data.account.level}` },
        { label: '連続せいかい', value: data.account.streak },
        { label: 'といた問題', value: data.summary.total },
        { label: 'せいかい率', value: `${data.summary.accuracy}%` },
      ].forEach((item) => {
        const box = document.createElement('div');
        box.className = 'stat';
        const value = document.createElement('span');
        value.className = 'value';
        value.textContent = item.value;
        const label = document.createElement('span');
        label.className = 'label';
        label.textContent = item.label;
        box.appendChild(value);
        box.appendChild(label);
        stats.appendChild(box);
      });

      renderPointList($('point-breakdown'), data.point_breakdown, false);
      renderPointList($('point-events'), data.recent_events, true);

      const list = $('wrong-list');
      list.innerHTML = '';
      data.summary.recent_wrong.forEach((item) => {
        const div = document.createElement('div');
        div.className = 'wrong-item';
        div.textContent = `${item.prompt} → こたえ: ${item.correct_answer}`;
        const time = document.createElement('span');
        time.textContent = `（${item.created_at}）`;
        div.appendChild(time);
        list.appendChild(div);
      });
    } catch (error) {
      console.error(error);
    }
  }

  async function loadAnalysis() {
    if (!state.account) return;
    try {
      const data = await api(`/api/accounts/${state.account.id}/analysis`);
      syncAccount(data.account);
      renderMissions(data.missions || []);
      renderWeakTopics(data.weak_topics || []);
    } catch (error) {
      console.error(error);
    }
  }

  function renderMissions(missions) {
    const list = $('mission-list');
    list.innerHTML = '';
    if (!missions.length) {
      list.textContent = 'ミッションは ありません';
      return;
    }
    missions.forEach((mission) => {
      const card = el('div', 'mission-card' + (mission.claimed ? ' claimed' : mission.done ? ' done' : ''));
      const head = el('div', 'mission-head');
      head.appendChild(el('div', 'mission-title', mission.title));
      const status = mission.claimed ? '受取済み' : mission.done ? '達成！' : `${mission.progress}/${mission.goal}`;
      head.appendChild(el('div', 'mission-status', status));
      card.appendChild(head);
      card.appendChild(el('div', 'mission-desc', mission.description));
      const resNames = { food: '食料', wood: '木材', stone: '石', coal: '石炭', iron: '鉄' };
      const rewards = [`+${mission.reward_points}pt`].concat(
        Object.entries(mission.reward_resources || {}).map(([k, v]) => `${resNames[k] || k}+${v}`)
      );
      card.appendChild(el('div', 'mission-reward', `ほうしゅう: ${rewards.join(' / ')}`));
      if (!mission.claimed) {
        const btn = el('button', 'small-btn' + (mission.done ? ' sub' : ''));
        btn.type = 'button';
        btn.textContent = mission.done ? '受け取る' : 'まだ';
        btn.disabled = !mission.done;
        btn.addEventListener('click', async () => {
          try {
            const data = await api('/api/missions/claim', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ account_id: state.account.id, mission_key: mission.key }),
            });
            syncAccount(data.account);
            renderMissions(data.missions || []);
            renderWeakTopics(data.weak_topics || []);
            await loadProgress();
            if (state.view === 'farm') await loadFarm();
            alert(`${mission.title} のほうしゅうを 受け取ったよ！`);
          } catch (error) {
            alert(error.message);
          }
        });
        card.appendChild(btn);
      }
      list.appendChild(card);
    });
  }

  function renderWeakTopics(topics) {
    const list = $('weak-topics');
    list.innerHTML = '';
    if (!topics.length) {
      list.textContent = 'まだ 分析データが ありません。問題を とくと にがてが 見えてきます。';
      return;
    }
    topics.forEach((item) => {
      const row = el('div', 'weak-item');
      const label = el('div', 'weak-label', `${item.subject} / ${item.topic}`);
      const meta = el('div', 'weak-meta', `正答率 ${item.accuracy}%（${item.correct}/${item.total}）`);
      row.appendChild(label);
      row.appendChild(meta);
      list.appendChild(row);
    });
  }

  async function createAccount() {
    const nickname = $('new-nickname').value.trim();
    const pin = $('new-pin').value.trim();
    const ageRaw = $('new-age').value.trim();
    const age = ageRaw === '' ? null : Number(ageRaw);
    if (!nickname || !/^\d{4}$/.test(pin)) {
      alert('なまえと PIN（4けた）を 入れてね');
      return;
    }
    if (age !== null && (!Number.isInteger(age) || age < 4 || age > 18)) {
      alert('年れいは 4〜18さいで 入れてね');
      return;
    }
    try {
      const created = await api('/api/accounts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nickname, pin, age }),
      });
      $('account-form').classList.add('hidden');
      $('new-nickname').value = '';
      $('new-pin').value = '';
      $('new-age').value = '';
      state.accounts = await api('/api/accounts');
      await selectAccount(created.id, { trusted: true });
    } catch (error) {
      alert(error.message);
    }
  }

  async function saveAge() {
    if (!state.account) return;
    const raw = $('account-age').value.trim();
    const age = raw === '' ? null : Number(raw);
    if (age !== null && (!Number.isInteger(age) || age < 4 || age > 18)) {
      alert('年れいは 4〜18さいで 入れてね');
      return;
    }
    try {
      const updated = await api(`/api/accounts/${state.account.id}/age`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ age }),
      });
      syncAccount(updated);
    } catch (error) {
      alert(error.message);
    }
  }

  async function deleteAccount() {
    if (!state.account) return;
    if (!confirm(`${state.account.nickname} の 記録を 全部 消しますか？`)) return;
    let pin = null;
    let trusted = true;
    if (state.account.has_pin) {
      pin = prompt('PIN（4けた）を いれてね');
      if (pin === null) return;
      trusted = false;
    }
    try {
      await api(`/api/accounts/${state.account.id}/delete`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pin, trusted }),
      });
      state.accounts = await api('/api/accounts');
      localStorage.removeItem('study_account_id');
      await selectAccount(state.accounts[0].id, { trusted: true });
    } catch (error) {
      alert(error.message);
    }
  }

  // ---------------- 農場GUI ----------------
  function webglFallback(name) {
    const screen = document.querySelector(name === 'farm' ? '.game-screen' : '.house-scene');
    if (screen) {
      const msg = el('div', 'webgl-error', '3D 表示を はじめられませんでした。ブラウザの WebGL 設定を ご確認ください。');
      screen.appendChild(msg);
    }
    return {
      updateFromFarm() {}, hidePanel() {}, getSelectedPlot() { return null; },
      reactToAction() {}, onEnter() {}, onLeave() {}, travelTo() {}, fish() {},
      setAreaListener() {}, setWorkshopListener() {}, setHouseListener() {},
      render() {}, say() {}, rest() {}, petCat() {},
    };
  }
  let farmGame;
  try { farmGame = createFarmGame({ $, el, state, farmPost, resLabel }); }
  catch (error) { console.error('牧場の 3D 初期化に失敗', error); farmGame = webglFallback('farm'); }

  // ---------------- 農場ゲーム ----------------
  const HOUSE_INFO = {
    home: {
      emoji: '🏡', name: 'わたしの おうち', subtitle: 'ランプの 光が やさしい お部屋',
      note: '窓の そとでは 牧場の 風の 音が しています。',
    },
    taro: {
      emoji: '🌿', name: 'たろうさんの いえ', subtitle: '畑の 話で いっぱいの お部屋',
      note: '机の 上に 野菜の 絵日記が 置いてあります。ポイントで 石炭や 鉄を 買えます。',
    },
    hana: {
      emoji: '🌸', name: 'はなさんの いえ', subtitle: 'お花と ミルクの かおりが する お部屋',
      note: 'どうぶつの 写真が たくさん 飾られています。',
    },
  };
  let currentHouseKey = 'home';
  let roomScene;
  try { roomScene = createRoomScene({ canvas: $('house-canvas'), overlay: $('house-overlay'), state }); }
  catch (error) { console.error('お部屋の 3D 初期化に失敗', error); roomScene = webglFallback('house'); }

  function renderHouseShop() {
    const panel = $('house-shop');
    const root = $('house-shop-items');
    if (!panel || !root) return;
    const isTaro = currentHouseKey === 'taro';
    panel.classList.toggle('hidden', !isTaro);
    const shopButton = $('house-shop-btn');
    if (shopButton) shopButton.classList.toggle('hidden', !isTaro);
    if (!isTaro) return;
    if (!state.farm && state.account) {
      if (state.houseShopLoading) return;
      state.houseShopLoading = true;
      loadFarm().then(() => {
        state.houseShopLoading = false;
        if (state.view === 'house' && currentHouseKey === 'taro') renderHouseShop();
      });
      return;
    }
    root.innerHTML = '';
    const offers = (state.farm && state.farm.catalog && state.farm.catalog.shop) || [];
    if (!offers.length) {
      root.appendChild(el('div', 'hint', 'お店は 準備中です'));
      return;
    }
    offers.forEach((offer) => {
      const card = el('div', 'house-shop-card');
      card.appendChild(el('div', 'title', `${offer.emoji} ${offer.name} ×${offer.amount}`));
      card.appendChild(el('div', 'desc', offer.description));
      const row = el('div', 'shop-row');
      const label = el('label', '', 'かう数');
      const input = document.createElement('input');
      input.type = 'number';
      input.min = '1';
      input.max = '9';
      input.value = '1';
      label.appendChild(input);
      const button = el('button', 'small-btn sub');
      button.type = 'button';
      const readCount = () => Math.max(1, Math.min(9, Number(input.value) || 1));
      const refreshButton = () => {
        const count = readCount();
        const price = Number(offer.cost?.points || 0) * count;
        button.textContent = `買う（${price}pt → ${resLabel(offer.resource)}+${offer.amount * count}）`;
        button.disabled = !state.account || (state.account.wallet || 0) < price;
      };
      input.addEventListener('input', refreshButton);
      button.addEventListener('click', async () => {
        if (!state.account) return;
        const result = await farmPost('/api/farm/shop/buy', {
          account_id: state.account.id, resource: offer.key, amount: readCount(),
        });
        if (result && result.event && result.event.message) houseSay(result.event.message);
        updateHouseView();
      });
      refreshButton();
      row.appendChild(label);
      row.appendChild(button);
      card.appendChild(row);
      root.appendChild(card);
    });
  }

  function updateHouseView() {
    const info = HOUSE_INFO[currentHouseKey] || HOUSE_INFO.home;
    $('house-title').textContent = `${info.emoji} ${info.name}`;
    $('house-subtitle').textContent = info.subtitle;
    $('house-note').textContent = info.note;
    $('house-owner').textContent = state.account ? `${state.account.nickname} の おへや` : 'おへや';
    $('house-scene').dataset.owner = currentHouseKey;
    renderHouseShop();
    roomScene.render(currentHouseKey, (state.farm && state.farm.inventory) || {});
    const storage = $('house-storage');
    storage.innerHTML = '';
    const entries = Object.entries((state.farm && state.farm.inventory) || {})
      .filter(([, value]) => Number(value) > 0);
    if (!entries.length) {
      storage.appendChild(el('span', 'house-storage-empty', 'まだ もちものは ないよ'));
    } else {
      entries.forEach(([key, value]) => storage.appendChild(el('span', 'house-item', `${resLabel(key)} ×${value}`)));
    }
  }

  function houseSay(text) {
    roomScene.say(text);
  }

  function openHouse(key) {
    currentHouseKey = HOUSE_INFO[key] ? key : 'home';
    if (currentHouseKey === 'taro' && state.account) {
      // 古い牧場データのままだと 売店が 準備中に 見えるので 最新を 取得する
      loadFarm().finally(() => setView('house'));
      return;
    }
    setView('house');
  }

  function setView(view) {
    state.view = view;
    $('drill-view').classList.toggle('hidden', view !== 'drill');
    $('farm-view').classList.toggle('hidden', view !== 'farm');
    $('house-view').classList.toggle('hidden', view !== 'house');
    $('mode-drill').classList.toggle('selected', view === 'drill');
    $('mode-farm').classList.toggle('selected', view === 'farm');
    if (state.farmTimer) {
      clearInterval(state.farmTimer);
      state.farmTimer = null;
    }
    if (view !== 'house') roomScene.onLeave();
    if (view === 'farm') {
      farmGame.onEnter();
      loadFarm();
      loadTests();
      state.farmTimer = setInterval(() => {
        if (state.view === 'farm') loadFarm(true);
      }, 3000);
    }
    if (view === 'house') {
      updateHouseView();
      roomScene.onEnter();
      houseSay('ただいま… ほっとするね');
    }
  }

  function farmSignature(data) {
    const plots = data.plots.map((p) => `${p.index}:${p.crop || '-'}:${p.ready ? 1 : 0}`).join('|');
    const animals = data.animals.map((a) => `${a.id}:${a.ready ? 1 : 0}:${a.fullness || 0}:${a.bond || 0}:${a.gift_bond_left ?? 0}`).join('|');
    const buildings = data.buildings.map((b) => `${b.key}:${b.count}`).join('|');
    const tools = (data.tools || []).map((t) => `${t.key}:${t.owned ? 1 : 0}`).join('|');
    const blueprints = (data.blueprints || []).map((b) => `${b.key}:${b.owned ? 1 : 0}`).join('|');
    const gathers = (data.gathers || []).map((g) => `${g.key}:${g.ready ? 1 : 0}:${g.locked ? 1 : 0}`).join('|');
    const workers = (data.workers || []).map((w) => `${w.key}:${w.hired ? 1 : 0}:${w.ready ? 1 : 0}:${w.bond || 0}`).join('|');
    const inventory = Object.entries(data.inventory || {}).map(([k, v]) => `${k}:${v}`).join('|');
    const skills = Object.values(data.skills || {}).map((s) => `${s.key}:${s.level}:${s.xp}`).join('|');
    const fishing = (data.fishing || []).map((f) => `${f.key}:${f.ready ? 1 : 0}:${f.remaining}`).join('|');
    const fishingRank = (data.fishing_profile || {}).rank || 0;
    const weather = `${(data.weather || {}).key || '-'}:${(data.weather || {}).date || ''}`;
    const visitors = (data.visitors || []).map((v) => `${v.id}:${v.bond}:${v.can_invite ? 1 : 0}:${v.gift_bond_left ?? 0}`).join('|');
    return [data.farm.unlocked_plots, data.farm.exp, data.account.wallet,
      data.expansion_cost, plots, animals, buildings, tools, blueprints,
      data.workshop_built ? 1 : 0, gathers, workers, inventory, skills, fishing, fishingRank,
      weather, visitors].join('#');
  }

  // 生育中だけ表示を書き換え、ボタンの作り直しでクリックが消えないようにする
  function updateFarmDynamic(data) {
    updateHud(data);
    const fishButton = $('game-fish');
    if (fishButton) fishButton.classList.toggle('fishing-ready', !!$('farm-canvas').dataset.fishingSpot);
    const hunger = Number(data.farm.hunger || 0);
    $('hunger-text').textContent = `${hunger}%`;
    $('hunger-bar-fill').style.width = `${Math.min(100, hunger)}%`;
    $('hunger-bar-fill').style.background = hunger >= 90 ? '#e74c3c' : hunger >= 70 ? '#f39c12' : '#4caf50';
    data.plots.forEach((plot) => {
      if (!plot.unlocked || !plot.crop || plot.ready) return;
      const cell = document.querySelector(`.plot[data-plot="${plot.index}"]`);
      if (!cell) return;
      const label = cell.querySelector('.remaining');
      if (label) label.textContent = `あと ${plot.remaining} 秒`;
      const fill = cell.querySelector('.mini-bar > div');
      if (fill) fill.style.width = `${Math.round(plot.progress * 100)}%`;
    });
    data.animals.forEach((animal) => {
      const card = document.querySelector(`.farm-card[data-animal-id="${animal.id}"]`);
      if (!card) return;
      const desc = card.querySelector('.desc');
      if (!desc) return;
      const need = animal.fullness_need || 80;
      const fullness = Number(animal.fullness || 0);
      desc.textContent = `満腹度 ${fullness}% / ${need}%  ${animal.ready ? '（生産OK！）' : '（えさが必要）'}`;
    });
    (data.gathers || []).forEach((spot) => {
      const card = document.querySelector(`.farm-card[data-gather-key="${spot.key}"]`);
      if (!card) return;
      const desc = card.querySelector('.desc');
      if (!desc) return;
      desc.textContent = spot.ready
        ? `${spot.resource_name} を 集められます！`
        : `あと ${spot.remaining} 秒`;
    });
    (data.workers || []).forEach((worker) => {
      if (!worker.hired || worker.ready) return;
      const card = document.querySelector(`.farm-card[data-worker-key="${worker.key}"]`);
      if (!card) return;
      const desc = card.querySelector('.desc');
      if (!desc) return;
      desc.textContent = `はたらき中… あと ${worker.remaining} 秒`;
    });
  }

  async function loadFarm(silent = false) {
    if (!state.account) return;
    try {
      const data = await api(`/api/farm?account_id=${state.account.id}`);
      state.farm = data;
      syncAccount(data.account);
      if (silent && state.farmSignature === farmSignature(data)) {
        updateFarmDynamic(data);
      } else {
        renderFarm(data);
      }
      if (state.view === 'farm') farmGame.updateFromFarm(data);
    } catch (error) {
      if (!silent) console.error(error);
    }
  }

  function showFarmMessage(text) {
    const box = $('farm-message');
    const toast = $('game-toast');
    if (!text) {
      box.classList.add('hidden');
      box.textContent = '';
      if (toast) toast.classList.add('hidden');
      return;
    }
    box.textContent = text;
    box.classList.remove('hidden');
    if (toast) {
      toast.textContent = text;
      toast.classList.remove('hidden');
      toast.style.animation = 'none';
      void toast.offsetWidth;
      toast.style.animation = '';
    }
    clearTimeout(showFarmMessage._timer);
    showFarmMessage._timer = setTimeout(() => {
      box.classList.add('hidden');
      if (toast) toast.classList.add('hidden');
    }, 5000);
  }

  async function farmPost(path, payload) {
    try {
      const before = state.farm;
      const data = await api(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      state.farm = data;
      syncAccount(data.account);
      renderFarm(data);
      farmGame.reactToAction(path, payload, data, before);
      if (data.event && data.event.message) showFarmMessage(`🎉 ${data.event.message}`);
      return data;
    } catch (error) {
      alert(error.message);
      return null;
    }
  }

  // ---------------- デイリーテスト ----------------
  function testSubjectLabel(key) {
    return key === 'japanese' ? '国語' : '算数';
  }

  function testRewardText(result) {
    const items = (result.reward_items || [])
      .map((item) => `${item.emoji}${item.name}×${item.amount}`)
      .join(' ');
    return `+${result.reward_points} pt${items ? ' ／ ' + items : ''}`;
  }

  function renderLeaderboard(leaderboard) {
    const wrap = el('div', 'leaderboard');
    (leaderboard || []).forEach((entry) => {
      const row = el('div', 'leaderboard-row' + (entry.is_user ? ' me' : ''));
      const rank = entry.rank === 1 ? '🥇' : entry.rank === 2 ? '🥈' : entry.rank === 3 ? '🥉' : `${entry.rank}位`;
      row.appendChild(el('span', 'lb-rank', rank));
      row.appendChild(el('span', 'lb-who', `${entry.emoji || ''} ${entry.name}`));
      row.appendChild(el('span', 'lb-score', `${entry.score}/${entry.total}`));
      row.appendChild(el('span', 'lb-time', `${entry.elapsed}秒`));
      wrap.appendChild(row);
    });
    return wrap;
  }

  function renderTestRivals(context) {
    const box = $('test-rivals');
    if (!box) return;
    box.innerHTML = '';
    (context ? context.rivals : []).forEach((rival) => {
      const card = el('div', 'rival-card');
      card.appendChild(el('span', 'rival-emoji', rival.emoji));
      const info = el('div', 'rival-info');
      info.appendChild(el('div', 'rival-name', rival.name));
      info.appendChild(el('div', 'rival-note', rival.note));
      card.appendChild(info);
      box.appendChild(card);
    });
  }

  function renderTestRewards(context) {
    const box = $('test-rewards');
    if (!box) return;
    box.innerHTML = '';
    (context ? context.rewards : []).forEach((reward) => {
      const row = el('div', 'test-reward-row');
      const rank = reward.rank === 1 ? '🥇' : reward.rank === 2 ? '🥈' : reward.rank === 3 ? '🥉' : `${reward.rank}位`;
      row.appendChild(el('span', 'test-reward-rank', rank));
      const items = (reward.resources || []).map((item) => `${item.emoji}${item.name}×${item.amount}`).join(' ');
      row.appendChild(el('span', 'test-reward-detail', `${reward.points}pt${items ? ' + ' + items : ''}`));
      box.appendChild(row);
    });
  }

  function renderTestPending(context) {
    const box = $('test-pending');
    if (!box) return;
    box.innerHTML = '';
    if (!context || !context.pending.length) {
      box.classList.add('hidden');
      return;
    }
    box.classList.remove('hidden');
    box.appendChild(el('h2', '', '🎁 受け取れる報酬'));
    box.appendChild(el('p', 'hint', '前の日のテスト結果です。ボタンでポイントとアイテムを受け取れます。'));
    context.pending.forEach((result) => {
      const card = el('div', 'test-result-card');
      const top = el('div', 'test-result-top');
      top.appendChild(el('b', '', `${result.test_date} 小${result.grade} ${result.subject_label}`));
      top.appendChild(el('span', 'test-rank', `${result.rank}位 ／ ${result.score}/${result.total}問`));
      card.appendChild(top);
      card.appendChild(el('div', 'test-result-reward', testRewardText(result)));
      const button = el('button', 'small-btn sub', '報酬を受け取る');
      button.addEventListener('click', () => claimTestReward(result.id, button));
      card.appendChild(button);
      box.appendChild(card);
    });
  }

  function renderTestHistory(context) {
    const box = $('test-history');
    if (!box) return;
    box.innerHTML = '';
    if (!context || !context.history.length) {
      box.textContent = 'まだ ありません。';
      return;
    }
    context.history.slice(0, 5).forEach((result) => {
      const row = el('div', 'test-history-row');
      row.appendChild(el('span', '', `${result.test_date} 小${result.grade} ${result.subject_label}`));
      row.appendChild(el('span', '', `${result.rank}位・${result.score}/${result.total}問`));
      row.appendChild(el('span', 'test-history-reward', testRewardText(result)));
      box.appendChild(row);
    });
  }

  function renderTestTodayResult(result, context) {
    const done = $('test-done');
    done.innerHTML = '';
    const card = el('div', 'test-result-card today');
    card.appendChild(el('h2', '', 'きょうの結果はっぴょう！'));
    const top = el('div', 'test-result-top');
    top.appendChild(el('b', '', `小${result.grade} ${result.subject_label}`));
    top.appendChild(el('span', 'test-rank', `${result.rank}位 ／ ${result.score}/${result.total}問`));
    card.appendChild(top);
    card.appendChild(el('div', 'test-result-reward', `報酬: ${testRewardText(result)}`));
    card.appendChild(el('p', 'hint', `報酬は ${context ? context.tomorrow : 'あした'} から 受け取れます。`));
    card.appendChild(renderLeaderboard(result.leaderboard));
    done.appendChild(card);
  }

  function renderTestSetup() {
    const grades = $('test-grades');
    if (!grades) return;
    grades.innerHTML = '';
    [1, 2, 3, 4, 5, 6].forEach((grade) => {
      grades.appendChild(makeChip(`小${grade}`, grade === state.testGrade, () => {
        state.testGrade = grade;
        renderTestSetup();
      }));
    });
    const subjects = $('test-subjects');
    subjects.innerHTML = '';
    [['math', '算数'], ['japanese', '国語']].forEach(([key, label]) => {
      subjects.appendChild(makeChip(label, key === state.testSubject, () => {
        state.testSubject = key;
        renderTestSetup();
      }, 'chip subject-tab'));
    });
  }

  function renderTestPanel() {
    const context = state.test;
    if (!$('daily-test')) return;
    $('test-window').textContent = context ? `${context.date} 開催中（${context.window}）` : '';
    renderTestRivals(context);
    renderTestRewards(context);
    renderTestPending(context);
    renderTestHistory(context);
    const setup = $('test-setup');
    const play = $('test-play');
    const done = $('test-done');
    if (state.testRun) {
      setup.classList.add('hidden');
      done.classList.add('hidden');
      play.classList.remove('hidden');
      return;
    }
    play.classList.add('hidden');
    if (context && context.today) {
      setup.classList.add('hidden');
      done.classList.remove('hidden');
      renderTestTodayResult(context.today, context);
    } else {
      setup.classList.remove('hidden');
      done.classList.add('hidden');
      renderTestSetup();
    }
  }

  async function loadTests() {
    if (!state.account) return;
    try {
      state.test = await api(`/api/tests?account_id=${state.account.id}`);
      renderTestPanel();
    } catch (error) {
      console.error(error);
    }
  }

  async function startDailyTest() {
    if (!state.account) return;
    const button = $('test-start');
    button.disabled = true;
    try {
      const data = await api('/api/tests/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          account_id: state.account.id,
          grade: state.testGrade,
          subject: state.testSubject,
        }),
      });
      state.testRun = {
        id: data.test_id, questions: data.questions, index: 0, correct: 0,
        grade: data.grade, subject: data.subject, locked: false, lastResult: null,
      };
      $('test-setup').classList.add('hidden');
      $('test-done').classList.add('hidden');
      $('test-play').classList.remove('hidden');
      renderTestQuestion();
      $('daily-test').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (error) {
      alert(error.message);
    } finally {
      button.disabled = false;
    }
  }

  function renderTestQuestion() {
    const run = state.testRun;
    if (!run) return;
    const question = run.questions[run.index];
    const total = run.questions.length;
    run.locked = false;
    $('test-progress-label').textContent = `${run.index + 1} / ${total} 問（小${run.grade} ${testSubjectLabel(run.subject)}）`;
    $('test-progress-bar').style.width = `${(run.index / total) * 100}%`;
    const passage = $('test-passage');
    passage.textContent = question.passage || '';
    passage.classList.toggle('hidden', !question.passage);
    $('test-question').textContent = question.prompt;

    const choices = $('test-choices');
    const inputArea = $('test-input-area');
    choices.innerHTML = '';
    inputArea.classList.toggle('hidden', question.choices.length > 0);
    choices.classList.toggle('hidden', question.choices.length === 0);
    question.choices.forEach((choice) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'choice';
      button.textContent = choice;
      button.addEventListener('click', () => submitTestAnswer(choice));
      choices.appendChild(button);
    });

    $('test-feedback').classList.add('hidden');
    $('test-next').classList.add('hidden');
    $('test-answer-input').value = '';
    $('test-answer-input').focus();
  }

  async function submitTestAnswer(value) {
    const run = state.testRun;
    if (!run || run.locked) return;
    run.locked = true;
    document.querySelectorAll('#test-choices .choice').forEach((node) => { node.disabled = true; });
    $('test-submit').disabled = true;
    try {
      const result = await api(`/api/tests/${run.id}/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question_id: run.questions[run.index].id, answer: value }),
      });
      if (result.correct) run.correct += 1;
      const feedback = $('test-feedback');
      feedback.className = 'feedback ' + (result.correct ? 'ok' : 'ng');
      feedback.innerHTML = '';
      feedback.appendChild(el('div', '', result.correct ? 'せいかい！ 🎉' : `おしい！ こたえは 「${result.correct_answer}」`));
      feedback.appendChild(el('span', 'note', result.explanation));
      feedback.classList.remove('hidden');

      const next = $('test-next');
      if (result.completed) {
        run.lastResult = result;
        next.textContent = '結果を見る ▶';
      } else {
        next.textContent = 'つぎへ ▶';
      }
      next.classList.remove('hidden');
    } catch (error) {
      alert(error.message);
      run.locked = false;
    } finally {
      $('test-submit').disabled = false;
    }
  }

  async function nextTestQuestion() {
    const run = state.testRun;
    if (!run) return;
    if (run.index + 1 < run.questions.length) {
      run.index += 1;
      renderTestQuestion();
      return;
    }
    if (run.lastResult) {
      state.testRun = null;
      await loadTests();
      $('daily-test').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }

  function quitTest() {
    if (!state.testRun) return;
    if (!confirm('テストを やめますか？ ここまでの こたえは テスト結果に なりません（学習履歴には 残ります）。')) return;
    state.testRun = null;
    $('test-play').classList.add('hidden');
    renderTestPanel();
  }

  async function claimTestReward(resultId, button) {
    if (button) button.disabled = true;
    try {
      const data = await api('/api/tests/claim', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account_id: state.account.id, result_id: resultId }),
      });
      syncAccount(data.account);
      if (state.farm) {
        state.farm.account = data.account;
        state.farm.inventory = data.inventory;
      }
      const items = (data.reward_items || []).map((item) => `${item.emoji}${item.name}×${item.amount}`).join(' ');
      showFarmMessage(`🎉 テスト報酬 +${data.reward.points} pt${items ? ' ／ ' + items : ''}`);
      await loadTests();
      await loadFarm(true);
    } catch (error) {
      if (button) button.disabled = false;
      alert(error.message);
    }
  }

  function renderStat(container, label, value) {
    const box = el('div', 'stat');
    box.appendChild(el('span', 'value', String(value)));
    box.appendChild(el('span', 'label', label));
    container.appendChild(box);
  }

  function setHud(id, text) {
    const chip = $(id);
    if (!chip) return;
    if (chip.textContent === text) return;
    chip.textContent = text;
    chip.classList.remove('pop');
    void chip.offsetWidth;
    chip.classList.add('pop');
  }

  function updateHud(data) {
    const farm = data.farm;
    const hunger = Number(farm.hunger || 0);
    setHud('hud-wallet', `💰 ${data.account.wallet}`);
    setHud('hud-level', `⭐ Lv.${farm.level}`);
    setHud('hud-hunger', `🍚 ${hunger}%`);
    setHud('hud-exp', `✦ ${farm.exp % 100}/100`);
    if (data.weather) setHud('hud-weather', `${data.weather.emoji || '☀️'} ${data.weather.name || 'はれ'}`);
    const mathSkill = (data.skills || {}).math;
    const japaneseSkill = (data.skills || {}).japanese;
    if (mathSkill) setHud('hud-math-skill', `📐 Lv.${mathSkill.level}`);
    if (japaneseSkill) setHud('hud-japanese-skill', `📖 Lv.${japaneseSkill.level}`);
    $('hud-hunger').classList.toggle('alert', hunger >= 70);
  }

  function renderSkillStatus(data) {
    const root = $('farm-skills');
    if (!root) return;
    root.innerHTML = '';
    (data.catalog.skills || []).forEach((meta) => {
      const skill = (data.skills || {})[meta.key];
      if (!skill) return;
      const card = el('div', 'farm-card skill-card');
      card.appendChild(el('div', 'title', `${skill.emoji} ${skill.name} Lv.${skill.level}（${skill.title}）`));
      card.appendChild(el('div', 'desc', skill.description));
      const bar = el('div', 'mini-bar skill-bar');
      const fill = el('div');
      fill.style.width = `${Math.round((skill.level_progress / skill.xp_per_level) * 100)}%`;
      fill.style.background = meta.key === 'math' ? '#4f8fe0' : '#e0839b';
      bar.appendChild(fill);
      card.appendChild(bar);
      card.appendChild(el('div', 'meta', skill.next_level
        ? `XP ${skill.level_progress}/${skill.xp_per_level} ・ Lv.${skill.next_level} まで あと ${skill.xp_to_next}`
        : `XP ${skill.xp} ・  最大レベル！`));
      root.appendChild(card);
    });
  }

  function renderFishing(data) {
    const root = $('farm-fishing');
    if (!root) return;
    root.innerHTML = '';
    const profile = data.fishing_profile || {};
    const summary = el('div', 'farm-card fishing-profile');
    summary.appendChild(el('div', 'title', `🎣 腕前: ${profile.rank_name || 'さかな 見習い'}（Lv.${profile.rank || 1}）`));
    summary.appendChild(el('div', 'desc',
      `算数 Lv.${(data.skills || {}).math?.level || 1} ＋ 国語 Lv.${(data.skills || {}).japanese?.level || 1} = スキル力 ${profile.power || 2}`));
    summary.appendChild(el('div', 'meta',
      `成功率 ${Math.round((profile.success_rate || 0) * 100)}% ・ 漁獲ボーナス +${profile.yield_bonus || 0} ・ 大物率 ${Math.round((profile.big_fish_rate || 0) * 100)}%`));
    summary.appendChild(el('div', 'event', '学習スキルが上がると、釣れる数と おおさかなの 確率が 増えます。'));
    root.appendChild(summary);
    (data.fishing || []).forEach((spot) => {
      const card = el('div', 'farm-card');
      card.appendChild(el('div', 'title', `${spot.emoji} ${spot.name}の釣り場`));
      card.appendChild(el('div', 'desc', spot.description));
      card.appendChild(el('div', 'meta', spot.ready ? '釣りできます！' : `あと ${spot.remaining} 秒`));
      const button = el('button', 'small-btn' + (spot.ready ? ' sub' : ''));
      button.type = 'button';
      button.textContent = spot.ready ? 'いまの場所で釣る' : `あと ${spot.remaining} 秒`;
      button.disabled = !spot.ready;
      button.addEventListener('click', () => farmGame.fish(spot.key));
      card.appendChild(button);
      root.appendChild(card);
    });
  }

  function renderWeather(data) {
    const root = $('farm-weather');
    if (!root) return;
    const w = data.weather || {};
    root.innerHTML = '';
    const card = el('div', 'farm-card weather-card');
    card.appendChild(el('div', 'title', `${w.emoji || '☀️'} きょうのおてんき: ${w.name || 'はれ'}`));
    card.appendChild(el('div', 'desc', w.description || '毎日 牧場で 遊ぼう'));
    card.appendChild(el('div', 'meta', w.hint || ''));
    card.appendChild(el('div', 'meta',
      `日付 ${w.date || '—'} ・ 作物の育ち方 ×${w.grow_factor ?? 1}`
      + (w.friendship_bonus ? ` ・ ひょう客のきずな +${w.friendship_bonus}` : '')));
    root.appendChild(card);
  }

  function renderCreatureGiftBar(data) {
    const source = $('creature-gift-source');
    if (!source) return;
    const prev = source.value || state.creatureGift;
    source.innerHTML = '';
    (data.catalog.resources || [])
      .filter((r) => ['food', 'dish'].includes(r.category) && (r.gift_value || 0) > 0)
      .forEach((r) => {
        const opt = document.createElement('option');
        opt.value = r.key;
        opt.textContent = `${r.emoji} ${r.name}（きずな+${r.gift_value}・${(data.inventory || {})[r.key] || 0}個）`;
        source.appendChild(opt);
      });
    if ([...source.options].some((o) => o.value === prev)) source.value = prev;
    state.creatureGift = source.value || 'vegetable';
    source.onchange = () => { state.creatureGift = source.value; };
    const amount = $('creature-gift-amount');
    if (amount) {
      state.creatureGiftAmount = Number(amount.value || 1);
      amount.onchange = () => { state.creatureGiftAmount = Number(amount.value || 1); };
    }
    const info = $('creature-gift-info');
    if (info) info.textContent = 'どうぶつ・ひょう客のカードから あげられます。なかよし度は 1回 +1、1日 最大 +2 まで。好物や天気も この上限を こえません。';
  }

  function renderVisitors(data) {
    const root = $('farm-visitors');
    if (!root) return;
    root.innerHTML = '';
    const visitors = data.visitors || [];
    if (!visitors.length) {
      root.appendChild(el('div', 'hint', 'ひょう客は 招待されるまで 広場に います。なかよし度を 少しずつ 上げてみてね。'));
      return;
    }
    const bonus = Number((data.weather || {}).friendship_bonus || 0);
    visitors.forEach((v) => {
      const card = el('div', 'farm-card visitor-card');
      card.dataset.visitorId = String(v.id);
      card.appendChild(el('div', 'title', `${v.emoji} ${v.nickname}（${v.name}）`));
      card.appendChild(el('div', 'desc',
        `${v.greeting || 'ひょっこり あそびに 来たよ！'} / ${v.personality_emoji || '✨'} ${v.personality_name || ''}`));
      const max = Number(v.bond_max || 10);
      const bond = Number(v.bond || 0);
      card.appendChild(el('div', 'meta relation',
        `なかよし度 ${bond} / ${max}（${v.friendship_title || 'はじめまして'}）`));
      const bar = el('div', 'mini-bar bond-bar');
      const fill = el('div');
      fill.style.width = `${Math.min(100, (bond / max) * 100)}%`;
      fill.style.background = '#ef8fa8';
      bar.appendChild(fill);
      card.appendChild(bar);
      card.appendChild(el('div', 'meta',
        `好物: ${resLabel(v.favorite_gift)}${bonus ? ` ・ きょうは きずな +${bonus}` : ''}`
        + ` ・ きょうの残り +${Number(v.gift_bond_left ?? 0)}`));
      if (v.can_follow) card.appendChild(el('div', 'meta follow-note', '🐾 なかよし度が 高いので ついてきます'));

      const giftBtn = el('button', 'small-btn sub visitor-gift-btn');
      giftBtn.type = 'button';
      giftBtn.textContent = `おくりもの（${resLabel(state.creatureGift)}）`;
      giftBtn.disabled = !((data.inventory || {})[state.creatureGift] > 0)
        || Number(v.gift_bond_left ?? 0) <= 0;
      giftBtn.addEventListener('click', () => farmPost('/api/farm/gift-visitor', {
        account_id: state.account.id, visitor_id: v.id,
        resource: state.creatureGift, amount: state.creatureGiftAmount,
      }));
      card.appendChild(giftBtn);

      const inviteBtn = el('button', 'small-btn visitor-invite-btn');
      inviteBtn.type = 'button';
      inviteBtn.textContent = v.can_invite ? '🐾 牧場に 招待する' : `なかよし度 ${max} で 招待できます`;
      inviteBtn.disabled = !v.can_invite;
      inviteBtn.addEventListener('click', () => farmPost('/api/farm/invite-visitor', {
        account_id: state.account.id, visitor_id: v.id,
      }));
      card.appendChild(inviteBtn);
      root.appendChild(card);
    });
  }

  function resourceName(data, key) {
    const m = (data?.catalog?.resources || []).find((r) => r.key === key);
    return m ? (m.emoji + m.name) : key;
  }

  function renderCity(data) {
    const city = data.city;
    if (!city) return;
    const m = city.metrics || {};
    const metrics = $('city-metrics');
    if (metrics) {
      metrics.innerHTML = '';
      const items = [
        { label: '????', value: `?${m.village_rank || 1}`, sub: `??? ${m.autonomy || 0}%` },
        { label: '??', value: `${m.population || 0}?`, sub: `??${m.housing || 0}` },
        { label: '??', value: `${m.power_supply || 0}/${m.power_demand || 0}`, sub: m.power_ok ? '??OK' : '???' },
        { label: '???', value: `${m.food_self_sufficiency || 0}%`, sub: `??${m.food_stock || 0}` },
        { label: '???', value: `${m.happiness || 0}`, sub: `??${m.stability || 0}` },
        { label: '????', value: `${m.clean_score || 0}`, sub: `??${Math.abs(m.pollution || 0)}` },
      ];
      items.forEach((it) => {
        const card = el('div', 'farm-card city-metric-card');
        card.innerHTML = `<div class="farm-card-title">${it.label}</div><div class="city-metric-value">${it.value}</div><div class="hint">${it.sub}</div>`;
        metrics.appendChild(card);
      });
    }

    const areas = $('city-areas');
    if (areas) {
      areas.innerHTML = '';
      (city.areas || []).forEach((a) => {
        const card = el('div', 'farm-card');
        const status = a.unlocked ? '????' : `????${a.unlock_cost}pt?`;
        card.innerHTML = `<div class="farm-card-title">${a.name}</div>
          <div class="hint">${a.description || ''}</div>
          <div class="hint">${status} / ?? ${a.parcel_count} / ?? ${a.flourishing_count} / ?? ${a.declining_count}</div>`;
        if (!a.unlocked) {
          const btn = el('button', 'small-btn');
          btn.textContent = '????';
          btn.addEventListener('click', () => farmPost('/api/farm/city/unlock-area', { account_id: state.account.id, area_key: a.key }));
          card.appendChild(btn);
        }
        areas.appendChild(card);
      });
    }

    const parcelSelect = $('city-parcel-select');
    const buildingSelect = $('city-building-select');
    if (parcelSelect) {
      parcelSelect.innerHTML = '';
      (city.parcels || []).forEach((p) => {
        if (!p.unlocked) return;
        const opt = document.createElement('option');
        opt.value = p.id;
        const b = p.building ? ` [${p.building.name}]` : ' [??]';
        opt.textContent = `${p.name} (${p.terrain})${b} - ${p.prosperity.label}`;
        parcelSelect.appendChild(opt);
      });
    }
    if (buildingSelect) {
      buildingSelect.innerHTML = '';
      (city.buildable || []).forEach((b) => {
        const opt = document.createElement('option');
        opt.value = b.key;
        const costs = Object.entries(b.cost_resources || {}).map(([k,v]) => `${resourceName(data, k)}x${v}`).join(' ');
        opt.textContent = `${b.emoji} ${b.name} (${b.cost_points}pt ${costs})`;
        buildingSelect.appendChild(opt);
      });
    }

    const info = $('city-build-info');
    const sel = (city.buildable || []).find((b) => b.key === (buildingSelect ? buildingSelect.value : ''));
    if (info) info.textContent = sel ? `${sel.description} / ????:${sel.tool || '??'} / ??:${sel.power > 0 ? '+' : ''}${sel.power}` : '';

    const parcels = $('city-parcels');
    if (parcels) {
      parcels.innerHTML = '';
      (city.parcels || []).forEach((p) => {
        const card = el('div', 'farm-card city-parcel-card ' + (p.prosperity.state || ''));
        const b = p.building;
        const bText = b ? `${b.emoji} ${b.name}` : '???';
        const r = p.resident;
        const rText = r ? `${r.emoji} ${r.name}（${r.occupation_name}）` : (b ? '住人なし' : '—');
        const produces = r && r.produces ? Object.entries(r.produces).filter(([,v]) => v > 0).map(([k,v]) => `${resourceName(data, k)}+${v}`).join(' ') : '';
        card.innerHTML = `<div class="farm-card-title">${p.name} <span class="parcel-state ${p.prosperity.state}">${p.prosperity.label}</span></div>
          <div class="hint">??:${p.terrain} / ${bText}</div>
          <div class="hint">住人: ${rText}${produces ? ` / 自律収集: ${produces}` : ''}</div>
          <div class="hint">${b ? b.description : '?????????'}</div>
          <div class="hint">???:${p.prosperity.score}</div>`;
        parcels.appendChild(card);
      });
    }
  }

  function renderFarm(data) {
    renderCity(data);
    if (!data) return;
    const farm = data.farm;
    const accountId = state.account.id;
    (data.catalog.resources || []).forEach((res) => { RES_NAMES[res.key] = res.name; });
    updateHud(data);
    renderWeather(data);
    renderCreatureGiftBar(data);
    renderVisitors(data);

    const status = $('farm-status');
    status.innerHTML = '';
    renderStat(status, '使えるポイント', data.account.wallet);
    renderStat(status, '農場レベル', `Lv.${farm.level}`);
    renderStat(status, '畑', `${farm.unlocked_plots} / ${farm.max_plots}`);
    const hunger = Number(farm.hunger || 0);
    renderStat(status, '空腹度', `${hunger}%`);
    $('farm-exp-bar').style.width = `${farm.exp % 100}%`;
    $('hunger-text').textContent = `${hunger}%`;
    $('hunger-bar-fill').style.width = `${Math.min(100, hunger)}%`;
    $('hunger-bar-fill').style.background = hunger >= 90 ? '#e74c3c' : hunger >= 70 ? '#f39c12' : '#4caf50';

    renderSkillStatus(data);
    renderFishing(data);
    const fishButton = $('game-fish');
    if (fishButton) fishButton.classList.toggle('fishing-ready', !!$('farm-canvas').dataset.fishingSpot);

    const inventory = $('farm-inventory');
    inventory.innerHTML = '';
    (data.catalog.resources || []).forEach((res) => {
      const amount = (data.inventory || {})[res.key] || 0;
      renderStat(inventory, `${res.emoji} ${res.name}`, amount);
    });
    const feedSource = $('feed-source');
    const prevFeed = feedSource.value;
    feedSource.innerHTML = '';
    (data.catalog.resources || [])
      .filter((r) => r.category === 'food' && r.key !== 'feed' && (r.feed_value || 0) > 0)
      .forEach((r) => {
        const opt = document.createElement('option');
        opt.value = r.key;
        opt.textContent = `${r.emoji} ${r.name} → 飼料${r.feed_value}`;
        feedSource.appendChild(opt);
      });
    if ([...feedSource.options].some(o => o.value === prevFeed)) feedSource.value = prevFeed;
    const updateFeedInfo = () => {
      const r = (data.catalog.resources || []).find(x => x.key === feedSource.value);
      $('feed-convert-info').textContent = r ? `1個で飼料${r.feed_value}個` : '';
    };
    feedSource.onchange = updateFeedInfo;
    updateFeedInfo();

    const dishMeta = (key) => (data.catalog.dishes || []).find((d) => d.key === key);
    const dishEffectText = (dish) => {
      const parts = [`空腹度-${dish.eat_value}`];
      if (dish.effects?.exp) parts.push(`牧場EXP+${dish.effects.exp}`);
      Object.entries(dish.effects?.skill_xp || {}).forEach(([key, value]) => {
        parts.push(`${RES_NAMES[key] || key}XP+${value}`);
      });
      if (dish.effects?.resident_bond) parts.push(`住人のきずな+${dish.effects.resident_bond}`);
      return parts.join(' / ');
    };
    const eatEffectText = (r) => {
      const dish = dishMeta(r.key);
      return dish ? dishEffectText({ ...r, effects: dish.effects }) : `空腹度-${r.eat_value}`;
    };
    const eatSource = $('eat-source');
    const prevEat = eatSource.value;
    eatSource.innerHTML = '';
    (data.catalog.resources || [])
      .filter((r) => ['food', 'dish'].includes(r.category) && (r.eat_value || 0) > 0)
      .forEach((r) => {
        const opt = document.createElement('option');
        opt.value = r.key;
        opt.textContent = `${r.emoji} ${r.name}（${eatEffectText(r)}）`;
        eatSource.appendChild(opt);
      });
    if ([...eatSource.options].some(o => o.value === prevEat)) eatSource.value = prevEat;
    const updateEatInfo = () => {
      const r = (data.catalog.resources || []).find(x => x.key === eatSource.value);
      $('eat-info').textContent = r ? `1個で ${eatEffectText(r)}` : '';
    };
    eatSource.onchange = updateEatInfo;
    updateEatInfo();

    const picker = $('seed-picker');
    picker.innerHTML = '';
    data.catalog.crops.forEach((crop) => {
      const button = el('button', 'seed' + (state.selectedCrop === crop.key ? ' selected' : ''));
      button.type = 'button';
      button.appendChild(document.createTextNode(
        `${crop.emoji} ${crop.name}（${crop.cost}pt・${crop.grow}秒・${resLabel(crop.resource)}+${crop.yield}）`
      ));
      button.addEventListener('click', () => {
        state.selectedCrop = crop.key;
        renderFarm(data);
      });
      picker.appendChild(button);
    });

    const grid = $('farm-grid');
    grid.innerHTML = '';
    data.plots.forEach((plot) => {
      const cell = el('div', 'plot' +
        (!plot.unlocked ? ' locked' : plot.ready ? ' ready' : plot.crop ? ' growing' : ''));
      cell.dataset.plot = String(plot.index);
      if (!plot.unlocked) {
        cell.textContent = '🔒 未開放';
      } else if (!plot.crop) {
        cell.textContent = '＋ たねを植える';
        cell.addEventListener('click', () => farmPost('/api/farm/plant', {
          account_id: accountId, plot: plot.index, crop: state.selectedCrop,
        }));
      } else {
        cell.appendChild(el('span', 'emoji', plot.emoji));
        if (plot.ready) {
          cell.appendChild(el('div', '', `収穫！ ${resLabel(plot.resource)}+${plot.yield || 0}`));
          cell.addEventListener('click', () => farmPost('/api/farm/harvest', {
            account_id: accountId, plot: plot.index,
          }));
        } else {
          cell.appendChild(el('div', 'remaining', `あと ${plot.remaining} 秒`));
          const bar = el('div', 'mini-bar');
          const fill = el('div');
          fill.style.width = `${Math.round(plot.progress * 100)}%`;
          bar.appendChild(fill);
          cell.appendChild(bar);
        }
      }
      grid.appendChild(cell);
    });

    const expand = $('farm-expand');
    if (data.expansion_cost === null) {
      expand.classList.add('hidden');
    } else {
      expand.classList.remove('hidden');
      expand.textContent = `畑を ひろげる（${data.expansion_cost} pt）`;
    }

    const animals = $('farm-animals');
    animals.innerHTML = '';
    const feedable = (data.catalog.resources || []).filter(r => ['vegetable','fruit','carrot','feed','fish','big_fish'].includes(r.key));
    data.animals.forEach((animal) => {
      const card = el('div', 'farm-card');
      card.dataset.animalId = String(animal.id);
      const title = animal.nickname ? `${animal.emoji} ${animal.nickname}（${animal.name}）` : `${animal.emoji} ${animal.name}`;
      card.appendChild(el('div', 'title', title));
      const personality = animal.personality_name ? `${animal.personality_emoji || ''} ${animal.personality_name}` : '';
      card.appendChild(el('div', 'meta',
        `${personality} ・ なかよし度 ${animal.bond ?? 0}/10`
        + `${animal.can_follow ? ' ・ 🐾 ついてきます' : ''}`));
      const need = animal.fullness_need || 80;
      const fullness = Number(animal.fullness || 0);
      card.appendChild(el('div', 'desc', `満腹度 ${fullness}% / ${need}%  ${animal.ready ? '（生産OK！）' : '（えさが必要）'}`));
      const bar = el('div', 'mini-bar');
      const fill = el('div');
      fill.style.width = `${Math.min(100, fullness)}%`;
      fill.style.background = animal.ready ? '#4caf50' : '#ff9800';
      bar.appendChild(fill);
      card.appendChild(bar);
      if (animal.last_event) card.appendChild(el('div', 'event', `最近: ${animal.last_event}`));

      const feedRow = el('div', 'actions');
      const sel = document.createElement('select');
      feedable.forEach(r => {
        const opt = document.createElement('option');
        opt.value = r.key;
        const have = (data.inventory || {})[r.key] || 0;
        opt.textContent = `${r.emoji}${r.name}(${have})`;
        sel.appendChild(opt);
      });
      sel.style.padding = '6px'; sel.style.borderRadius = '8px';
      const feedBtn = el('button', 'small-btn');
      feedBtn.type = 'button';
      feedBtn.textContent = 'えさをあげる';
      feedBtn.addEventListener('click', () => farmPost('/api/farm/feed-animal', {
        account_id: accountId, animal_id: animal.id, resource: sel.value, amount: 1,
      }));
      feedRow.appendChild(sel);
      feedRow.appendChild(feedBtn);
      card.appendChild(feedRow);

      const giftBtn = el('button', 'small-btn sub gift-creature-btn');
      giftBtn.type = 'button';
      giftBtn.textContent = `おくりもの（${resLabel(state.creatureGift)}）`;
      giftBtn.disabled = !((data.inventory || {})[state.creatureGift] > 0)
        || Number(animal.gift_bond_left ?? 0) <= 0;
      giftBtn.addEventListener('click', () => farmPost('/api/farm/gift-animal', {
        account_id: accountId, animal_id: animal.id,
        resource: state.creatureGift, amount: state.creatureGiftAmount,
      }));
      card.appendChild(giftBtn);

      const button = el('button', 'small-btn' + (animal.ready ? ' sub' : ''));
      button.type = 'button';
      button.textContent = animal.ready ? `集める（${resLabel(animal.resource)}+${animal.yield}）` : `満腹度 ${need}% で生産`;
      button.disabled = !animal.ready;
      button.addEventListener('click', () => farmPost('/api/farm/collect-animal', {
        account_id: accountId, animal_id: animal.id,
      }));
      card.appendChild(button);
      animals.appendChild(card);
    });
    data.catalog.animals.forEach((animal) => {
      if (animal.encounter_only) return;
      const card = el('div', 'farm-card');
      card.appendChild(el('div', 'title', `${animal.emoji} ${animal.name}`));
      card.appendChild(el('div', 'desc',
        `畑の収穫物をあげると満腹度UP。${animal.fullness_need || 80}%で ${animal.product_emoji}${animal.product}（${resLabel(animal.resource)}+${animal.yield}）`));
      card.appendChild(el('div', 'meta', '買うと 個性と なまえが つきます'));
      const button = el('button', 'small-btn');
      button.type = 'button';
      button.textContent = `買う（${animal.cost} pt）`;
      button.addEventListener('click', () => farmPost('/api/farm/buy-animal', {
        account_id: accountId, animal: animal.key,
      }));
      card.appendChild(button);
      animals.appendChild(card);
    });

    const gathers = $('farm-gathers');
    gathers.innerHTML = '';
    (data.gathers || []).forEach((spot) => {
      const card = el('div', 'farm-card' + (spot.locked ? ' locked' : ''));
      card.dataset.gatherKey = spot.key;
      card.appendChild(el('div', 'title', `${spot.emoji} ${spot.name}`));
      if (spot.locked) {
        card.appendChild(el('div', 'desc', `🔒 ${spot.required_tool_name || '道具'} が必要`));
      } else {
        card.appendChild(el('div', 'desc',
          spot.ready ? `${spot.resource_name} を 集められます！` : `あと ${spot.remaining} 秒`));
      }
      const button = el('button', 'small-btn' + (spot.ready ? ' sub' : ''));
      button.type = 'button';
      if (spot.locked) {
        button.textContent = `${spot.required_tool_name} が必要`;
        button.disabled = true;
      } else {
        button.textContent = spot.ready ? `集める（${spot.resource_name}+${spot.yield}）` : 'まだ 集められない';
        button.disabled = !spot.ready;
      }
      button.addEventListener('click', () => farmPost('/api/farm/gather', {
        account_id: accountId, spot: spot.key,
      }));
      card.appendChild(button);
      gathers.appendChild(card);
    });

    const workers = $('farm-workers');
    workers.innerHTML = '';
    const fmtRes = (obj) => Object.entries(obj || {}).map(([k, v]) => `${resLabel(k)}+${v}`).join(' / ');
    const fmtCost = (cost) => {
      if (typeof cost === 'number') return `${cost}pt`;
      const parts = [];
      if (cost && cost.points) parts.push(`${cost.points}pt`);
      Object.entries(cost || {}).forEach(([k, v]) => { if (k !== 'points') parts.push(`${resLabel(k)}${v}`); });
      return parts.join(' + ');
    };
    const missingCost = (cost) => {
      const own = data.inventory || {};
      const lack = [];
      if ((cost?.points || 0) > (data.account.wallet || 0)) {
        lack.push(`pt ${data.account.wallet || 0}/${cost.points}`);
      }
      Object.entries(cost || {}).forEach(([k, v]) => {
        if (k === 'points') return;
        const have = own[k] || 0;
        if (have < v) lack.push(`${resLabel(k)} ${have}/${v}`);
      });
      return lack;
    };

    function renderDishes() {
      const root = $('farm-dishes');
      if (!root) return;
      const amount = Number($('dish-amount')?.value || 1);
      root.innerHTML = '';
      const dishes = data.catalog.dishes || [];
      if (!dishes.length) {
        root.appendChild(el('div', 'hint', 'まだ レシピが ありません。'));
        return;
      }
      dishes.forEach((dish) => {
        const card = el('div', 'farm-card');
        card.dataset.dishKey = dish.key;
        card.appendChild(el('div', 'title', `${dish.emoji} ${dish.name}`));
        card.appendChild(el('div', 'desc', dish.description));
        card.appendChild(el('div', 'meta', `材料: ${fmtRes(dish.ingredients)}`));
        const eatValue = (data.catalog.resources || []).find((r) => r.key === dish.key)?.eat_value || 0;
        card.appendChild(el('div', 'meta', `効果: ${dishEffectText({ eat_value: eatValue, effects: dish.effects })}`));
        const lack = Object.entries(dish.ingredients || {})
          .filter(([key, need]) => ((data.inventory || {})[key] || 0) < need * amount)
          .map(([key, need]) => `${resLabel(key)} ${(data.inventory || {})[key] || 0}/${need * amount}`);
        const button = el('button', 'small-btn' + (lack.length ? '' : ' sub'));
        button.type = 'button';
        button.disabled = lack.length > 0;
        button.textContent = lack.length ? `材料不足: ${lack.join(' / ')}` : `つくる（${amount}こ）`;
        button.addEventListener('click', () => farmPost('/api/farm/cook', {
          account_id: accountId, dish: dish.key, amount,
        }));
        card.appendChild(button);
        root.appendChild(card);
      });
    }
    $('dish-amount').onchange = renderDishes;

    function updateGiftInfo() {
      const info = $('gift-info');
      if (!info) return;
      const source = (data.catalog.resources || []).find((r) => r.key === state.selectedGift);
      const worker = (data.workers || []).find((w) => w.key === state.selectedGiftWorker);
      document.querySelectorAll('.gift-worker-btn').forEach((button) => {
        button.textContent = `おくりもの（${resLabel(state.selectedGift)}）`;
        button.disabled = !((data.inventory || {})[state.selectedGift] > 0);
      });
      if (!source || !worker) {
        info.textContent = '出会った住人と おくりものを えらんでね';
        return;
      }
      const favorite = (worker.favorite_foods || []).includes(state.selectedGift);
      info.textContent = `${worker.name} の きずな +${(source.gift_value || 0) * (state.selectedGiftAmount || 1)}`
        + (favorite ? '（好物なので さらに +2×数）' : '');
    }

    function renderGiftControls() {
      const source = $('gift-source');
      const workerSelect = $('gift-worker');
      if (!source || !workerSelect) return;
      const prevResource = source.value || state.selectedGift;
      source.innerHTML = '';
      (data.catalog.resources || [])
        .filter((r) => ['food', 'dish'].includes(r.category) && (r.gift_value || 0) > 0)
        .forEach((r) => {
          const opt = document.createElement('option');
          opt.value = r.key;
          opt.textContent = `${r.emoji} ${r.name}（きずな+${r.gift_value}）`;
          source.appendChild(opt);
        });
      if ([...source.options].some((o) => o.value === prevResource)) source.value = prevResource;
      state.selectedGift = source.value || 'vegetable';

      const prevWorker = workerSelect.value || state.selectedGiftWorker;
      workerSelect.innerHTML = '';
      (data.workers || []).forEach((w) => {
        const opt = document.createElement('option');
        opt.value = w.key;
        opt.textContent = `${w.emoji} ${w.name}（${w.relationship_name || 'はじめまして'}）`;
        workerSelect.appendChild(opt);
      });
      if ([...workerSelect.options].some((o) => o.value === prevWorker)) workerSelect.value = prevWorker;
      state.selectedGiftWorker = workerSelect.value || null;

      const amountSelect = $('gift-amount');
      state.selectedGiftAmount = Number(amountSelect?.value || 1);
      source.onchange = () => { state.selectedGift = source.value; updateGiftInfo(); };
      workerSelect.onchange = () => { state.selectedGiftWorker = workerSelect.value; updateGiftInfo(); };
      if (amountSelect) amountSelect.onchange = () => {
        state.selectedGiftAmount = Number(amountSelect.value || 1);
        updateGiftInfo();
      };
      const cityBuild = $('city-build-btn');
      if (cityBuild) cityBuild.onclick = () => {
        const parcel_id = $('city-parcel-select')?.value;
        const building_key = $('city-building-select')?.value;
        if (!parcel_id || !building_key) return;
        farmPost('/api/farm/city/build', { account_id: accountId, parcel_id, building_key });
      };
      const cityDemolish = $('city-demolish-btn');
      if (cityDemolish) cityDemolish.onclick = () => {
        const parcel_id = $('city-parcel-select')?.value;
        if (!parcel_id) return;
        if (!confirm('????????????????')) return;
        farmPost('/api/farm/city/demolish', { account_id: accountId, parcel_id });
      };
      const cityBuildingSelect = $('city-building-select');
      if (cityBuildingSelect) cityBuildingSelect.onchange = () => { if (currentFarm) renderCity(currentFarm); };

      const send = $('gift-send-btn');
      if (send) {
        send.disabled = !state.selectedGiftWorker;
        send.onclick = () => {
          if (!state.selectedGiftWorker) return;
          farmPost('/api/farm/gift-worker', {
            account_id: accountId,
            worker_key: state.selectedGiftWorker,
            resource: state.selectedGift,
            amount: state.selectedGiftAmount,
          });
        };
      }
      updateGiftInfo();
    }

    const runToolAction = (action) => {
      if (action === 'water_crop') {
        const plot = farmGame.getSelectedPlot();
        if (plot === null || plot === undefined) {
          alert('畑マップで 水やりしたい畑を 選んでください');
          return;
        }
        farmPost('/api/farm/tool-action', { account_id: accountId, action, plot });
        return;
      }
      farmPost('/api/farm/tool-action', { account_id: accountId, action });
    };

    function renderGameToolbar() {
      const bar = $('game-toolbar');
      if (!bar) return;
      bar.innerHTML = '';
      const ownedTools = [...(data.tools || []), ...(data.blueprints || [])].filter(t => t.owned);
      if (!ownedTools.length) {
        bar.appendChild(el('div', 'hint', 'まだ どうぐが ありません'));
        return;
      }
      ownedTools.forEach((tool) => {
        (tool.unlocks || []).forEach((action) => {
          if (action === 'mine_coal' || action === 'mine_iron' || action === 'ride_boat') return;
          const label = action === 'water_crop' ? '🚿 水やり'
            : action === 'chop_bonus' ? '🪓 木材+4'
            : action === 'craft_bundle' ? '⚙️ 鉄に加工'
            : action === 'chop_many' ? '🪓 まとめ切り'
            : action === 'water_all' ? '🚿 一斉水やり'
            : action === 'mine_deep' ? '🌀 深部採掘'
            : action === 'field_survey' ? '🧭 畑を調べる'
            : action === 'story_time' ? '📖 絵本を読む'
            : tool.unlock_label || action;
          const btn = el('button', 'tool-btn');
          btn.type = 'button';
          btn.appendChild(el('span', '', label));
          btn.appendChild(el('span', 'tool-key', tool.name));
          btn.addEventListener('click', () => runToolAction(action));
          bar.appendChild(btn);
        });
      });
    }

    function renderWorkshop() {
      const root = $('farm-workshop');
      if (!root) return;
      root.innerHTML = '';
      const built = !!data.workshop_built;
      const shop = (data.catalog.buildings || []).find(b => b.key === 'workshop');
      const head = el('div', 'workshop-head');
      head.appendChild(el('div', 'workshop-title', `🔧 工房ステータス: ${built ? '完成！' : 'まだ建っていません'}`));
      head.appendChild(el('div', 'workshop-status', built
        ? '開発レシピが すべて 使えるようになりました'
        : `建設に必要: ${shop ? fmtCost(shop.cost) : '250pt / 資材'}`));
      if (!built && shop) {
        const buildBtn = el('button', 'small-btn sub');
        buildBtn.type = 'button';
        const lack = missingCost(shop.cost);
        buildBtn.textContent = lack.length ? `工房を建てる（不足: ${lack.join(' / ')}）` : `工房を建てる（${fmtCost(shop.cost)}）`;
        buildBtn.disabled = lack.length > 0;
        buildBtn.addEventListener('click', () => farmPost('/api/farm/buy-building', {
          account_id: accountId, building: 'workshop',
        }));
        head.appendChild(buildBtn);
      }
      root.appendChild(head);

      const grid = el('div', 'recipe-grid');
      (data.blueprints || []).forEach((bp) => {
        const card = el('div', 'recipe-card' + (bp.owned ? ' owned' : ''));
        card.appendChild(el('div', 'title', `${bp.emoji} ${bp.name}${bp.owned ? ' ✅' : ''}`));
        card.appendChild(el('div', 'desc', bp.description));
        card.appendChild(el('div', 'meta', `できること: ${bp.unlock_label || '—'}`));
        card.appendChild(el('div', 'meta', `前提: ${bp.prereq_name || '—'}${bp.prereq_met ? ' クリア' : ' 未取得'}`));
        const currentSkill = (data.skills || {})[bp.required_skill];
        if (bp.required_skill) {
          card.appendChild(el('div', 'meta', `スキル: ${bp.required_skill_name} Lv.${bp.required_skill_level}`
            + `（${bp.skill_met ? 'クリア' : `今は Lv.${currentSkill ? currentSkill.level : 0}`}）`));
        }
        const lack = missingCost(bp.cost);
        card.appendChild(el('div', 'need', bp.owned ? '開発済み' : lack.length ? `不足: ${lack.join(' / ')}` : `資材OK（${fmtCost(bp.cost)}）`));
        const canDevelop = !bp.owned && built && bp.prereq_met && bp.skill_met && !lack.length;
        const btn = el('button', 'small-btn' + (canDevelop ? ' sub' : ''));
        btn.type = 'button';
        btn.disabled = !canDevelop;
        btn.textContent = bp.owned ? '開発済み' : !built ? '工房が必要'
          : !bp.prereq_met ? `${bp.prereq_name} が必要`
          : !bp.skill_met ? `${bp.required_skill_name} Lv.${bp.required_skill_level} が必要`
          : lack.length ? '資材が足りません'
          : `開発する（${fmtCost(bp.cost)}）`;
        btn.addEventListener('click', () => farmPost('/api/farm/develop-tool', {
          account_id: accountId, tool: bp.key,
        }));
        card.appendChild(btn);
        grid.appendChild(card);
      });
      root.appendChild(grid);
    }
    const metWorkers = data.workers || [];
    if (!metWorkers.length) {
      workers.appendChild(el('div', 'hint', 'まだ 出会った人はいません。ドリルで 学習すると 出会えることがあります。'));
    }
    metWorkers.forEach((worker) => {
      const card = el('div', 'farm-card');
      card.dataset.workerKey = worker.key;
      card.appendChild(el('div', 'title', `${worker.emoji} ${worker.name}（${worker.role}）`));
      card.appendChild(el('div', 'desc', worker.description));
      card.appendChild(el('div', 'meta', `仕事: ${worker.work_interval}秒ごとに ${fmtRes(worker.yield)}`));
      card.appendChild(el('div', 'meta relation', `きずな: ${worker.bond || 0}（${worker.relationship_name || 'はじめまして'}）`));
      const favorites = (worker.favorite_foods || []).map((key) => resLabel(key)).join(' / ') || '—';
      card.appendChild(el('div', 'meta', `好物: ${favorites}`));
      if (worker.yield_bonus) {
        card.appendChild(el('div', 'meta', `なかよし効果: 仕事 +${worker.yield_bonus}% / 間隔 -${worker.interval_cut}秒`));
      }
      const giftButton = el('button', 'small-btn sub gift-worker-btn');
      giftButton.type = 'button';
      giftButton.textContent = `おくりもの（${resLabel(state.selectedGift)}）`;
      giftButton.disabled = !((data.inventory || {})[state.selectedGift] > 0);
      giftButton.addEventListener('click', () => farmPost('/api/farm/gift-worker', {
        account_id: accountId,
        worker_key: worker.key,
        resource: state.selectedGift,
        amount: state.selectedGiftAmount,
      }));
      card.appendChild(giftButton);
      if (!worker.hired) {
        card.appendChild(el('div', 'meta', `雇うコスト: ${fmtCost(worker.hire_cost)}`));
        const button = el('button', 'small-btn');
        button.type = 'button';
        button.textContent = `雇う（${fmtCost(worker.hire_cost)}）`;
        button.addEventListener('click', () => farmPost('/api/farm/hire-worker', {
          account_id: accountId, worker_key: worker.key,
        }));
        card.appendChild(button);
      } else {
        const status = worker.ready ? '仕事完了！受け取れます' : `はたらき中… あと ${worker.remaining} 秒`;
        card.appendChild(el('div', 'desc', status));
        const button = el('button', 'small-btn' + (worker.ready ? ' sub' : ''));
        button.type = 'button';
        button.textContent = worker.ready ? `受け取る（${fmtRes(worker.yield)}）` : 'はたらき中';
        button.disabled = !worker.ready;
        button.addEventListener('click', () => farmPost('/api/farm/collect-worker', {
          account_id: accountId, worker_key: worker.key,
        }));
        card.appendChild(button);
      }
      workers.appendChild(card);
    });

    const toolsWrap = $('farm-tools');
    toolsWrap.innerHTML = '';
    (data.tools || []).forEach((tool) => {
      const card = el('div', 'farm-card' + (tool.owned ? ' owned' : tool.prereq_met ? '' : ' locked'));
      card.appendChild(el('div', 'title', `${tool.emoji} ${tool.name} ${tool.owned ? '✅' : `（G${tool.grade}）`}`));
      card.appendChild(el('div', 'desc', tool.description));
      card.appendChild(el('div', 'meta', `解放: ${tool.unlock_label || '—'}`));
      if (tool.prereq_name) card.appendChild(el('div', 'meta', `前提: ${tool.prereq_name}${tool.prereq_met ? ' OK' : ' 未取得'}`));
      if (!tool.owned) {
        card.appendChild(el('div', 'meta', `コスト: ${fmtCost(tool.cost)}`));
        const button = el('button', 'small-btn');
        button.type = 'button';
        button.disabled = !tool.prereq_met;
        button.textContent = tool.prereq_met ? `買う（${fmtCost(tool.cost)}）` : `前提: ${tool.prereq_name} が必要`;
        button.addEventListener('click', () => farmPost('/api/farm/buy-tool', {
          account_id: accountId, tool: tool.key,
        }));
        card.appendChild(button);
      } else {
        // tool actions
        (tool.unlocks || []).forEach((action) => {
          if (action === 'mine_coal' || action === 'mine_iron') return; // gather unlocks, no button
          const btn = el('button', 'small-btn sub');
          btn.type = 'button';
          if (action === 'water_crop') {
            btn.textContent = '水やりする（選択中の畑）';
            btn.addEventListener('click', () => {
              const plot = farmGame.getSelectedPlot();
              if (plot === null || plot === undefined) { alert('畑マップで水やりしたい畑を選んでください'); return; }
              farmPost('/api/farm/tool-action', { account_id: accountId, action, plot });
            });
          } else if (action === 'chop_bonus') {
            btn.textContent = '木材ボーナス採集（木材+4）';
            btn.addEventListener('click', () => farmPost('/api/farm/tool-action', { account_id: accountId, action }));
          } else if (action === 'craft_bundle') {
            btn.textContent = '資材加工（木材3+石2→鉄1）';
            btn.addEventListener('click', () => farmPost('/api/farm/tool-action', { account_id: accountId, action }));
          } else {
            btn.textContent = tool.unlock_label || action;
            btn.addEventListener('click', () => farmPost('/api/farm/tool-action', { account_id: accountId, action }));
          }
          card.appendChild(btn);
        });
      }
      toolsWrap.appendChild(card);
    });

    const buildings = $('farm-buildings');
    buildings.innerHTML = '';
    const owned = {};
    data.buildings.forEach((building) => { owned[building.key] = building.count; });
    data.catalog.buildings.forEach((building) => {
      const card = el('div', 'farm-card');
      card.appendChild(el('div', 'title', `${building.emoji} ${building.name}${owned[building.key] ? ` × ${owned[building.key]}` : ''}`));
      card.appendChild(el('div', 'desc', building.description));
      card.appendChild(el('div', 'meta', `コスト: ${fmtCost(building.cost)}`));
      const button = el('button', 'small-btn');
      button.type = 'button';
      button.textContent = `建てる（${fmtCost(building.cost)}）`;
      button.addEventListener('click', () => farmPost('/api/farm/buy-building', {
        account_id: accountId, building: building.key,
      }));
      card.appendChild(button);
      buildings.appendChild(card);
    });
    renderDishes();
    renderGiftControls();
    renderGameToolbar();
    renderWorkshop();
    state.farmSignature = farmSignature(data);
    farmGame.updateFromFarm(data);
  }

  async function init() {
    try {
      state.cfg = await api('/api/config');
      state.accounts = await api('/api/accounts');
      renderFilters();
      renderAccounts();
      const remembered = Number(localStorage.getItem('study_account_id'));
      const target = state.accounts.find((item) => item.id === remembered) || state.accounts[0];
      if (target) {
        await selectAccount(target.id, { trusted: true });
      } else {
        loadLearningStage();
      }
    } catch (error) {
      alert('設定の読み込みに失敗しました: ' + error.message);
    }
  }

  $('start').addEventListener('click', startQuiz);
  $('again').addEventListener('click', startQuiz);
  $('back').addEventListener('click', () => { show('setup'); loadProgress(); loadAnalysis(); });
  $('quit').addEventListener('click', () => { show('setup'); loadProgress(); loadAnalysis(); });
  $('count').addEventListener('change', (e) => { state.count = Number(e.target.value); });
  $('difficulty').addEventListener('change', (e) => { state.difficulty = e.target.value; renderStageHint(); });
  $('submit').addEventListener('click', () => submitAnswer($('answer-input').value));
  $('answer-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') submitAnswer($('answer-input').value);
  });
  $('next').addEventListener('click', () => {
    state.index += 1;
    if (state.index < state.questions.length) renderQuestion();
    else showResult();
  });
  $('clear-progress').addEventListener('click', async () => {
    if (!state.account) return;
    if (!confirm('このアカウントの 記録と ポイントを 全部 消しますか？')) return;
    await api(`/api/progress?account_id=${state.account.id}`, { method: 'DELETE' });
    await loadProgress();
    await loadAnalysis();
  });

  $('account-login').addEventListener('click', () => {
    selectAccount(Number($('account-select').value));
  });
  $('account-new').addEventListener('click', () => {
    $('account-form').classList.toggle('hidden');
    $('new-nickname').focus();
  });
  $('create-account').addEventListener('click', createAccount);
  $('account-delete').addEventListener('click', deleteAccount);
  $('save-age').addEventListener('click', saveAge);

  $('adaptive').addEventListener('change', (e) => { state.adaptive = e.target.checked; });
  $('refresh-analysis').addEventListener('click', () => loadAnalysis());

  $('mode-drill').addEventListener('click', () => setView('drill'));
  $('mode-farm').addEventListener('click', () => setView('farm'));
  $('go-study-room').addEventListener('click', () => setView('drill'));
  $('go-farm-room').addEventListener('click', () => setView('farm'));
  $('farm-refresh').addEventListener('click', () => loadFarm());
  $('game-fish').addEventListener('click', () => farmGame.fish());
  $('game-test').addEventListener('click', () => {
    setView('farm');
    loadTests();
    $('daily-test').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  $('test-start').addEventListener('click', startDailyTest);
  $('test-quit').addEventListener('click', quitTest);
  $('test-submit').addEventListener('click', () => submitTestAnswer($('test-answer-input').value));
  $('test-answer-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') submitTestAnswer($('test-answer-input').value);
  });
  $('test-next').addEventListener('click', nextTestQuestion);

  const AREA_NAMES = {
    field: '🌾 畑エリア', pasture: '🐄 どうぶつの牧場', village: '🏠 働き手のむら',
    forest: '🌲 もりと こうみゃく', plaza: '🌻 ひろば', workshop: '🔧 道具工房',
  };
  function focusWorkshop() {
    farmGame.travelTo('workshop');
    const panel = $('farm-workshop');
    if (panel) {
      panel.scrollIntoView({ behavior: 'smooth', block: 'center' });
      panel.classList.add('spotlight');
      setTimeout(() => panel.classList.remove('spotlight'), 1600);
    }
  }
  farmGame.setAreaListener((area) => {
    const label = $('game-area-name');
    if (label) label.textContent = AREA_NAMES[area] || AREA_NAMES.field;
    document.querySelectorAll('.area-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.area === area);
    });
  });
  farmGame.setWorkshopListener(focusWorkshop);
  farmGame.setHouseListener(openHouse);
  document.querySelectorAll('.area-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const area = btn.dataset.area;
      if (area === 'workshop') focusWorkshop();
      else farmGame.travelTo(area);
    });
  });

  $('house-back').addEventListener('click', () => setView('farm'));
  document.querySelectorAll('[data-house-action]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const action = btn.dataset.houseAction;
      if (action === 'rest') {
        roomScene.rest();
      } else if (action === 'pet') {
        roomScene.petCat();
      } else if (action === 'storage') {
        $('house-storage').classList.toggle('hidden');
        houseSay('もちもの を みてみよう');
      } else if (action === 'shop') {
        const panel = $('house-shop');
        if (panel) panel.scrollIntoView({ behavior: 'smooth', block: 'center' });
        houseSay('ポイントで 石炭や 鉄を 買えるよ');
      } else if (action === 'farm') {
        setView('farm');
      }
    });
  });

  $('farm-expand').addEventListener('click', () => {
    farmPost('/api/farm/expand', { account_id: state.account.id });
  });
  $('feed-convert-btn').addEventListener('click', () => {
    if (!state.account) return;
    const resource = $('feed-source').value;
    const amount = Number($('feed-amount').value || 1);
    farmPost('/api/farm/convert-feed', { account_id: state.account.id, resource, amount });
  });
  $('eat-btn').addEventListener('click', () => {
    if (!state.account) return;
    const resource = $('eat-source').value;
    const amount = Number($('eat-amount').value || 1);
    farmPost('/api/farm/eat', { account_id: state.account.id, resource, amount });
  });

  init();
  setView('drill');
})();
