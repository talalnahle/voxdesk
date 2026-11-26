# Setting up VoxDesk

The **Setup** tab in the app walks you through these four steps. This page has the details.

## 1. ElevenLabs API key

1. Create an account at [elevenlabs.io](https://elevenlabs.io), or sign in.
2. Open **[Settings › API keys](https://elevenlabs.io/app/settings/api-keys)** and click **Create API key**.
3. Name it `VoxDesk`. Under **permissions**, allow at least:
   - **ElevenLabs Agents: Write** (to create your agent and run calls),
   - **Voices: Read** (to list your voices),
   - **Text to Speech: Access**.
4. Copy the key. It starts with `sk_` and is shown only once.
5. In VoxDesk › Setup, paste it and click **Save key**. VoxDesk checks the key and stores it in Windows Credential Manager.

> Never share your key or commit it to git. If it leaks, delete it on the ElevenLabs website and create a new one.

**Your own voice:** to make the assistant sound like you, create an Instant Voice Clone in ElevenLabs (**Voices › Add a new voice**), with your consent and only for your own voice. It then appears at the top of the voice list in VoxDesk.

## 2. Audio (VB-Audio Virtual Cable)

VoxDesk needs a virtual cable to put the assistant's voice into the call's microphone.

1. Download **VB-CABLE Driver** from [vb-audio.com/Cable](https://vb-audio.com/Cable/), unzip it, run `VBCABLE_Setup_x64.exe` **as administrator**, and restart Windows.
2. Open **Settings › System › Sound**:
   - **Output:** your real speakers or headphones (not "CABLE Input"). The installer sometimes switches this, so set it back.
   - **Input:** **CABLE Output (VB-Audio Virtual Cable)**.
3. In VoxDesk › Setup, click **Check audio**.

During WhatsApp calls VoxDesk also sets WhatsApp's own microphone to *CABLE Output*.

**Tip:** VoxDesk listens to your default speakers. If you use headphones as the default output, the call audio is still captured from them.

## 3. WhatsApp Desktop

1. Install **WhatsApp** from the Microsoft Store and link it to your phone (WhatsApp on the phone › Linked devices).
2. Keep its language **English** (VoxDesk finds the *Accept call* and *End call* buttons by name).
3. Leave it running. VoxDesk starts it for you when it is closed.

## 4. Phone Link (optional, cellular line)

1. Open **Phone Link**, pair your Android phone, and allow **Calls** (Phone Link sets up Bluetooth for calls).
2. Incoming cellular calls show a Windows notification *"Incoming Call · via Phone Link"*, which VoxDesk answers with **Accept on PC**.
3. Outbound cellular calls are experimental: Phone Link moves their audio back to the phone after a few seconds.

## 5. Create your assistant and turn it on

1. In Setup, enter your name, pick a voice and click **Create assistant**. This creates an agent named `VoxDesk - <your name>` in your ElevenLabs account. You can see it at *elevenlabs.io › Agents*.
2. Turn the service **on** (the switch at the top right). The tray icon turns green.
3. Call your WhatsApp number from another phone. VoxDesk answers after a few rings.

Change languages, the greeting, the prompt or the voice in **Settings**, then click **Save and update agent**.

## Troubleshooting

| Problem | Fix |
|---|---|
| The caller hears nothing | Default **input** must be *CABLE Output*. In WhatsApp's call window › audio settings, check the microphone is *CABLE Output*. |
| The assistant hears nothing | Default **output** must be your real speakers, not *CABLE Input*. |
| It doesn't pick up | Is the service on (green tray icon)? Is the answer mode *Everyone*? Is WhatsApp Desktop in English and running? |
| "Key rejected" | Check the key's permissions (step 1) and that it was copied completely. |
| The call doesn't hang up | Update WhatsApp Desktop. If the button names changed, open an issue with the "hang-up steps" line from the log. |

Logs: `%APPDATA%\VoxDesk\logs\voxdesk.log`. Transcripts: `%APPDATA%\VoxDesk\calls\`.
