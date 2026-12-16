type Platform = {
	identifier: string;
	name: string;
	styles: Styles;
}

type Style = {
	identifier: string;
	name: string;
	fieldgroups: FieldGroupDefinition[];
	settings: Setting[];
	preview_renderer: string;
	preview_data: Record<string, string>;
}

type Placeholder = {
	label: LocalizableString;
	sample: string;
	required_context: string[];
	group: LocalizableString;
}

type Styles = Record<string, Style>
type Placeholders = Record<string, Placeholder>
type PlaceholderConfig = Record<string, Placeholders>
type Platforms = Platform[]

type BaseFieldGroupDefinition = {
	type: FieldGroupType;
	identifier: string;
	name: string;
	description: string;
	required: boolean;
}

type FieldGroupDefinition
	= PlaceholderFieldGroupDefinition | PredefinedFieldGroupDefinition

type FieldGroupDisplay = 'plain' | 'with_label'
type FieldGroupType = 'placeholder' | 'predefined'
type FieldContentType = 'text' | 'image'

type PlaceholderFieldGroupDefinition = BaseFieldGroupDefinition & {
	type: 'placeholder';
	content_type: FieldContentType;
	default_entries: FieldEntry[];
	min_entries: number | null;
	max_entries: number | null;
	context_args: string[];
	overflows: string[];
	default_overflow: string | null;
}

type PredefinedFieldGroupDefinition = BaseFieldGroupDefinition & {
	type: 'predefined';
	default_active: boolean;
}

type LocalizableString = null | string | Record<string, string>

type PlaceholderFieldEntry = {
	type: 'placeholder';
	label: LocalizableString;
	content?: string;
}

type CustomFieldEntry = {
	type: 'custom';
	label?: LocalizableString;
	content?: LocalizableString;
}

type FieldEntry = PlaceholderFieldEntry | CustomFieldEntry

type Setting = {
	identifier: string;
	label: string;
	type: 'text' | 'image' | 'color' | 'float' | 'bool';
	required: boolean;
	help_text: string;
	default: string | number | boolean;
}
type SettingValue = string | number | boolean | WalletFile | { url: string }

type PlaceholderFieldGroupConfig = {
	entries: Array<FieldEntry>;
	overflow: string | null;
}

type PredefinedFieldGroupConfig = {
	active: boolean;
}

type FieldGroupConfig
	= PlaceholderFieldGroupConfig | PredefinedFieldGroupConfig

type LayoutData = {
	fieldgroups?: Record<string, FieldGroupConfig>;
	settings?: Record<string, any>;
}

type PlatformLayout = {
	style: string;
	fieldgroups: Record<string, FieldGroupConfig>;
	settings: Record<string, SettingValue>;
	file_settings: Record<string, WalletFile>;
}
type ServerPlatformLayout = {
	platform: string;
	style: string;
	layout: {
		fieldgroups: Record<string, FieldGroupConfig>;
		settings: Record<string, SettingValue>;
	};
	file_settings: Record<string, WalletFile>;
}
type ServerWalletLayout = {
	name: string;
	platform_layouts: ServerPlatformLayout[];
}

type ServerSideFile = { url: string; name: string }
type ClientSideFile = ServerSideFile & { file: File; identifier?: string; }
type RemovedFile = { file: null }
type WalletFile = ServerSideFile | ClientSideFile | RemovedFile

type PreviewProps = {
	data: any;
	fieldgroups: Record<string, FieldGroupConfig>;
	fieldgroupContents: Record<
		string,
		{ label?: LocalizableString; content: LocalizableString }
	>;
	settings: Record<string, SettingValue>;
}

type SelectEntry = {
	label: string;
	value: string | null;
	group?: string | null;
}
