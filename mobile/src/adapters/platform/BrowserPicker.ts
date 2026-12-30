import { defineComponent, h, type PropType } from 'vue'

// Keep native controls inside the form on both sides of a viewport change.
export default defineComponent({
  props: {
    mode: String, fields: String, label: String, value: [String,Number],
    range: Array as PropType<string[]>, disabled:Boolean,
  },
  emits:['change'],
  setup(props,{emit}){
    return () => {
      const month = props.fields === 'month'
      const common = {
        class: month ? 'browser-month' : 'input browser-field',
        disabled: props.disabled,
        'aria-label': props.label,
        onChange: (event:Event) => emit('change',(event.target as HTMLInputElement).value),
      }
      if(props.mode === 'date') return h('input',{...common,type:month ? 'month' : 'date',value:props.value ?? ''})
      return h('select',{...common,value:String(props.value ?? -1)},[
        h('option',{value:'-1',disabled:true},'请选择'),
        ...(props.range??[]).map((label,i)=>h('option',{value:String(i)},label))
      ])
    }
  }
})
