import { useHouseWritable } from '../../data/readiness';
import { useState, type FormEvent } from 'react';
import { supabase } from '../../data/supabase';
import { useSession } from '../../data/session';
import { CHARACTERS, characterKeys } from '../../game/characters';
import { OFFLINE_HINT } from '../../lib/online';
import { setMotion, useSettings, type MotionPref } from '../../lib/settings';
import { SoundSettings } from './SoundSettings';
import { isStandalone } from '../../lib/standalone';
import { CharacterIcon } from '../../ui/CharacterIcon';
import { StatusPanel } from '../status/StatusPanel';
import { GuideScreen } from './GuideScreen';
import { NotificationHistory } from './NotificationHistory';
import { NotificationsSection } from './NotificationsSection';
import { RenameHouse } from './RenameHouse';

const COLOURS = ['#E8527A', '#7FD6B2', '#8CC8FF', '#FFD86B', '#FF8FA3'];
const inputClass = 'w-full border-2 border-ink bg-white p-2 text-ink';

export function SettingsScreen({ onClose }: { onClose: () => void }) {
  const { profile, room, members, refresh, signOut } = useSession();
  const online = useHouseWritable();
  const { motion } = useSettings();
  const [guide, setGuide] = useState(false);
  const [history, setHistory] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [accent, setAccent] = useState(profile?.accent_color ?? COLOURS[0]);
  const [character, setCharacter] = useState(profile?.character_key ?? characterKeys[0]);
  const [characterChanged, setCharacterChanged] = useState(false);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState(profile?.display_name ?? '');

  if (guide) return <GuideScreen onClose={() => setGuide(false)} />;
  if (history) return <NotificationHistory onClose={() => setHistory(false)} />;

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!profile || !online || saving) return;
    setSaving(true);
    setMsg(null);
    try {
      const { error } = await supabase
        .from('profiles')
        .update({
          display_name: name.trim(),
          accent_color: accent,
          ...(characterChanged ? { character_key: character } : {}),
        })
        .eq('id', profile.id);
      if (error) throw error;
      await refresh();
      setCharacterChanged(false);
      setMsg('Saved.');
    } catch {
      setMsg("Couldn't save. Try again.");
    } finally {
      setSaving(false);
    }
  }

  async function copyCode() {
    if (!room) return;
    try {
      await navigator.clipboard.writeText(room.invite_code);
      setCopied(true);
    } catch {
      setMsg(`Your code is ${room.invite_code}`);
    }
  }

  return (
    <div
      className="h-full overflow-y-auto p-4"
      style={{
        paddingTop: 'calc(env(safe-area-inset-top) + 16px)',
        paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)',
      }}
    >
      <div className="mx-auto max-w-xl space-y-4">
        <div className="flex items-center justify-between">
          <h1 className="font-pixel text-2xl">Settings</h1>
          <button className="pixel-btn" onClick={onClose}>
            Done
          </button>
        </div>

        <button className="pixel-btn w-full" onClick={() => setGuide(true)}>
          How Pocket Home works
        </button>

        {room && (
          <section className="pixel-panel space-y-2 p-4 text-sm" aria-label="Room">
            <RenameHouse />
            <p>
              Invite code:{' '}
              <strong className="font-mono text-lg font-bold tracking-widest">
                {room.invite_code}
              </strong>{' '}
              <button className="underline" onClick={copyCode}>
                {copied ? 'Copied' : 'Copy'}
              </button>
            </p>
            <p>{members.map((m) => m.display_name).join(' and ')}</p>
            {members.length >= 2 && (
              <p className="text-berry-strong">
                You're both in. In the Supabase dashboard, turn off public sign-ups (Authentication,
                Sign In / Providers).
              </p>
            )}
          </section>
        )}

        <form
          onSubmit={save}
          className="pixel-panel space-y-3 p-4"
          aria-label="Your profile"
          aria-busy={saving}
        >
          <h2 className="font-pixel text-lg">Your profile</h2>
          <label className="block text-sm">
            Display name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={40}
              disabled={saving}
              className={inputClass}
            />
          </label>
          <fieldset>
            <legend className="text-sm">Character</legend>
            <p className="text-xs">Eight free looks. Choose one, then save your profile.</p>
            {!characterKeys.includes(character) && (
              <p className="text-xs">
                Your saved look is from a newer version. It stays saved unless you choose another.
              </p>
            )}
            <div
              className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4"
              role="radiogroup"
              aria-label="Character"
            >
              {characterKeys.map((c) => (
                <label
                  key={c}
                  className={`relative flex cursor-pointer flex-col items-center gap-2 border-2 p-2 text-xs has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ink ${character === c ? 'border-berry-strong bg-butter' : 'border-ink/40 bg-white'}`}
                  style={{ minHeight: 44 }}
                >
                  <input
                    className="absolute inset-0 z-10 m-0 h-full w-full cursor-pointer opacity-0"
                    type="radio"
                    name="character"
                    value={c}
                    checked={character === c}
                    disabled={saving}
                    onChange={() => {
                      setCharacter(c);
                      setCharacterChanged(true);
                      setMsg(null);
                    }}
                  />
                  <CharacterIcon character={c} accent={accent} />
                  <span className="font-pixel">{CHARACTERS[c].name}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="text-sm">Accent colour</legend>
            <div className="mt-1 flex gap-2">
              {COLOURS.map((c) => (
                <button
                  key={c}
                  type="button"
                  aria-label={`Colour ${c}`}
                  aria-pressed={accent === c}
                  disabled={saving}
                  onClick={() => setAccent(c)}
                  className="h-11 w-11 border-2 border-ink"
                  style={{
                    background: c,
                    outline: accent === c ? '3px solid var(--ink)' : undefined,
                  }}
                />
              ))}
            </div>
          </fieldset>
          <button
            className="pixel-btn"
            disabled={!online || saving}
            title={online ? undefined : OFFLINE_HINT}
          >
            {saving ? 'Saving…' : 'Save profile'}
          </button>
          {msg && (
            <p className="text-sm" role="status">
              {msg}
            </p>
          )}
        </form>

        <section className="pixel-panel space-y-3 p-4" aria-label="Sound and motion">
          <h2 className="font-pixel text-lg">Sound and motion</h2>
          <SoundSettings />
          <label className="block text-sm">
            Animations
            <select
              value={motion}
              onChange={(e) => setMotion(e.target.value as MotionPref)}
              className={inputClass}
            >
              <option value="system">Follow my device</option>
              <option value="reduce">Reduce animations</option>
              <option value="full">Always animate</option>
            </select>
          </label>
        </section>

        <NotificationsSection onHistory={() => setHistory(true)} />

        <section className="pixel-panel space-y-2 p-4 text-sm" aria-label="Install this app">
          <h2 className="font-pixel text-lg">Install this app</h2>
          {isStandalone() ? (
            <p>You're using the installed app.</p>
          ) : (
            <>
              <p>
                Pocket Home is a PWA, so there is no App Store. Your browser installs it, and you
                get a home-screen icon that opens it full-screen without browser bars.
              </p>
              <p className="font-semibold">On iPhone (Safari only)</p>
              <ol className="list-decimal space-y-1 pl-5">
                <li>Open the deployed address in Safari.</li>
                <li>Tap Share, then Add to Home Screen, then Add.</li>
                <li>Open Pocket Home from the new icon and sign in again there.</li>
              </ol>
              <p>
                It must be the deployed (HTTPS) address, not a localhost one. On Android, use
                Install app in Chrome's menu.
              </p>
            </>
          )}
        </section>

        <section className="pixel-panel space-y-2 p-4 text-sm" aria-label="About">
          <h2 className="font-pixel text-lg">About</h2>
          <p>Pocket Home version {__APP_VERSION__}</p>
          <p>
            Art: LimeZu, Modern Interiors (limezu.itch.io). Animals: inkBubi, Forest Animal Pack
            (CC0); the dog is original art. Fonts: Pixelify Sans and Inter (OFL).
          </p>
          <p>
            Characters Ari, Bea, Kai and Noor: Ordinary Bumblebee (CC0).{' '}
            <a href="/assets/characters/bumblebee/v1/NOTICE.txt" target="_blank" rel="noreferrer">
              Character sources and licence
            </a>
            .
          </p>
          <p>
            Room furniture:{' '}
            <a href="https://bitglow.itch.io/" target="_blank" rel="noreferrer">
              Bitglow
            </a>
            ,{' '}
            <a
              href="https://biruk-okami.itch.io/pixel-bathroom-pack-free-demo"
              target="_blank"
              rel="noreferrer"
            >
              Biruk Okami
            </a>
            ,{' '}
            <a href="https://stcrbcn.itch.io/furniture-office-set" target="_blank" rel="noreferrer">
              Antea
            </a>{' '}
            (
            <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
              CC BY 4.0
            </a>
            ), and{' '}
            <a
              href="https://luizatorello.itch.io/frozentauruss-furniture-pack"
              target="_blank"
              rel="noreferrer"
            >
              FrozenTaurus / LuizaTorello
            </a>
            . Adapted for Pocket Home.{' '}
            <a href="/assets/rooms/NOTICE.txt" target="_blank" rel="noreferrer">
              Sources, changes and permissions
            </a>
            .
          </p>
        </section>

        <details className="pixel-panel p-4 text-sm">
          <summary className="cursor-pointer font-pixel text-lg">Connection check</summary>
          <div className="mt-2">
            <StatusPanel />
          </div>
        </details>

        <button className="pixel-btn" onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
    </div>
  );
}
